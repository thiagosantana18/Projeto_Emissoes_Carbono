"""
IA LOCAL: modelo generativo pequeno (Hugging Face Transformers + PyTorch) rodando no próprio computador, sem nuvem.

Camadas (cada uma testável sem baixar nada):
  * MotorHF     — a única parte que fala com torch/transformers (imports tardios).
  * MotorLocal  — carga preguiçosa com trava e espera após falha, uma geração por vez, fila limitada, mapeamento de erros.
  * ClienteLocal — mesma interface dos clientes online (`gerar(sistema, usuario, max_tokens) -> RespostaLLM`).

Decisões: offline por padrão (o download é um passo explícito: `python Code/llm/baixar_modelo.py`); decodificação gulosa
(determinística: mesmo texto, mesmo resumo); blocos <think> removidos; limites de contexto e de tempo para proteger máquinas modestas.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

from ..llm.errors import ErroLLM, FalhaInferenciaError, ModeloIndisponivelError, ModeloOcupadoError, TextoInvalidoError
from .config import ConfigIA
from .errors import IARespostaInvalidaError, IATempoLimiteError
from .provedores import RespostaLLM

log = logging.getLogger("esg.ia.local")
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def dependencias_instaladas() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("torch", "transformers"))


def cache_presente(cfg: ConfigIA) -> bool:
    return (cfg.local_pasta_cache / ("models--" + cfg.local_modelo.replace("/", "--"))).is_dir()


@dataclass
class SaidaGeracao:
    texto: str
    tokens_entrada: int
    tokens_saida: int
    terminou: bool            # True: o modelo chegou ao fim natural da resposta (EOS)
    tempo_esgotado: bool = False


class MotorHF:
    """Implementação real. Só aqui existem torch/transformers."""

    def __init__(self, cfg: ConfigIA):
        self.cfg = cfg
        self._tok = self._modelo = self._torch = None
        self._device = "cpu"
        self._eos: set = set()

    @property
    def dispositivo(self) -> str:
        return self._device

    def carregar(self) -> None:
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        import torch  # noqa: WPS433  (dependência opcional e pesada)
        from transformers import AutoModelForCausalLM, AutoTokenizer

        c = self.cfg
        if c.local_threads:
            torch.set_num_threads(c.local_threads)
        c.local_pasta_cache.mkdir(parents=True, exist_ok=True)
        comuns = dict(cache_dir=str(c.local_pasta_cache), local_files_only=c.local_offline)
        tok = AutoTokenizer.from_pretrained(c.local_modelo, **comuns)
        modelo = AutoModelForCausalLM.from_pretrained(c.local_modelo, **comuns)
        device = "cuda" if c.local_dispositivo in ("cuda", "auto") and torch.cuda.is_available() else "cpu"
        dtype = {"float32": torch.float32, "bfloat16": torch.bfloat16, "float16": torch.float16}[c.local_dtype]
        if device == "cpu" and dtype == torch.float16:
            dtype = torch.float32                      # float16 em CPU é lento/instável
        modelo = modelo.to(device=device, dtype=dtype)  # explícito: independe do dtype padrão da versão do transformers
        modelo.eval()
        eos = getattr(modelo.generation_config, "eos_token_id", None)
        eos = set(eos) if isinstance(eos, (list, tuple)) else ({eos} if eos is not None else set())
        if tok.eos_token_id is not None:
            eos.add(tok.eos_token_id)
        self._tok, self._modelo, self._torch, self._device, self._eos = tok, modelo, torch, device, eos

    def gerar(self, mensagens: list, max_new_tokens: int, max_time_s: float) -> SaidaGeracao:
        tok, modelo, torch = self._tok, self._modelo, self._torch
        try:
            prompt = tok.apply_chat_template(mensagens, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except Exception:  # noqa: BLE001  (modelo sem template de chat: formato genérico)
            prompt = "\n\n".join(f"{m['role']}: {m['content']}" for m in mensagens) + "\n\nassistant:"
        enc = tok([prompt], return_tensors="pt")
        enc = {k: v.to(self._device) for k, v in enc.items()}
        n_in = int(enc["input_ids"].shape[1])
        if n_in > self.cfg.local_max_contexto:
            raise TextoInvalidoError(f"O prompt tem {n_in} tokens; o limite da IA local é {self.cfg.local_max_contexto}.",
                                     sugestao="Envie menos texto por vez (a sumarização já divide em lotes) ou aumente ESG_LOCAL_MAX_CONTEXTO.")
        inicio = time.perf_counter()
        pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        with torch.no_grad():
            saida = modelo.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False, max_time=max_time_s,
                                    repetition_penalty=1.05, temperature=None, top_p=None, top_k=None, pad_token_id=pad)
        ids = saida[0][n_in:].tolist()
        texto = tok.decode(ids, skip_special_tokens=True)
        terminou = bool(ids) and ids[-1] in self._eos
        esgotou = (not terminou) and len(ids) < max_new_tokens and (time.perf_counter() - inicio) >= max_time_s * 0.98
        return SaidaGeracao(texto, n_in, len(ids), terminou, esgotou)


class MotorLocal:
    """Carga única e segura + uma geração por vez + fila limitada. `impl` é o motor real (ou um falso, nos testes)."""

    def __init__(self, cfg: ConfigIA, impl=None, relogio: Callable[[], float] = time.monotonic):
        self.cfg, self._impl, self._relogio = cfg, impl or MotorHF(cfg), relogio
        self._lock_carga, self._lock_geracao = threading.Lock(), threading.Lock()
        self._fila = threading.BoundedSemaphore(cfg.local_max_pendentes)
        self._carregado = False
        self._tempo_carga: Optional[float] = None
        self._ultimo_erro: Optional[str] = None
        self._ultima_falha: Optional[float] = None

    def _sugestao(self) -> str:
        if not dependencias_instaladas():
            return "Instale as dependências: pip install -r requirements-llm.txt"
        if self.cfg.local_offline and not cache_presente(self.cfg):
            return ("O modelo ainda não foi baixado. Execute uma vez: python Code/llm/baixar_modelo.py --resumo "
                    "(ou defina ESG_LOCAL_OFFLINE=0 para permitir o download automático).")
        return "Verifique memória e disco disponíveis. Diagnóstico: python Code/llm/verificar_ia_local.py"

    def carregar(self, forcar: bool = False) -> None:
        if self._carregado and not forcar:
            return
        with self._lock_carga:
            if self._carregado and not forcar:
                return
            if not forcar and self._ultima_falha is not None:
                decorrido = self._relogio() - self._ultima_falha
                if decorrido < self.cfg.local_cooldown_s:
                    raise ModeloIndisponivelError(f"A IA local está indisponível: {self._ultimo_erro}", sugestao=self._sugestao(),
                                                  retry_after=int(self.cfg.local_cooldown_s - decorrido) + 1)
            inicio = time.perf_counter()
            try:
                self._impl.carregar()
            except ErroLLM as exc:
                self._falhou(exc.mensagem)
                raise
            except ImportError as exc:
                msg = f"Dependências da IA local ausentes ({exc})."
                self._falhou(msg)
                raise ModeloIndisponivelError(msg, sugestao=self._sugestao()) from exc
            except Exception as exc:  # noqa: BLE001  (OSError sem cache/rede, MemoryError, ValueError...)
                msg = f"Falha ao carregar '{self.cfg.local_modelo}': {type(exc).__name__}: {exc}"
                self._falhou(msg)
                raise ModeloIndisponivelError(msg, sugestao=self._sugestao()) from exc
            self._carregado, self._tempo_carga, self._ultimo_erro, self._ultima_falha = True, round(time.perf_counter() - inicio, 2), None, None
            log.info("IA local '%s' carregada em %.1fs.", self.cfg.local_modelo, self._tempo_carga)

    def _falhou(self, msg: str) -> None:
        self._ultimo_erro, self._ultima_falha = msg, self._relogio()
        log.error("Falha ao carregar a IA local: %s", msg)

    def gerar(self, mensagens: list, max_new_tokens: int) -> SaidaGeracao:
        if not self._fila.acquire(blocking=False):
            raise ModeloOcupadoError("A IA local está ocupada com outras gerações.", sugestao="Aguarde o término e tente de novo.", retry_after=15)
        try:
            self.carregar()
            with self._lock_geracao:
                try:
                    saida = self._impl.gerar(mensagens, max_new_tokens, self.cfg.local_timeout_s)
                except ErroLLM:
                    raise
                except MemoryError as exc:
                    raise FalhaInferenciaError("Memória insuficiente para gerar com a IA local.",
                                               sugestao="Feche outros programas, use ESG_LOCAL_DTYPE=bfloat16 ou um modelo menor.") from exc
                except Exception as exc:  # noqa: BLE001
                    raise FalhaInferenciaError(f"Erro na geração local: {type(exc).__name__}: {exc}",
                                               sugestao="Rode: python Code/llm/verificar_ia_local.py") from exc
        finally:
            self._fila.release()
        if saida.tempo_esgotado:
            raise IATempoLimiteError(f"A IA local não terminou em {self.cfg.local_timeout_s:g} s.",
                                     sugestao="Envie menos texto, aumente ESG_LOCAL_TIMEOUT ou use um computador/modelo mais rápido.")
        return saida

    def status(self) -> dict:
        c = self.cfg
        return {"modelo": c.local_modelo, "carregado": self._carregado, "dependencias_instaladas": dependencias_instaladas(),
                "cache_presente": cache_presente(c), "offline": c.local_offline,
                "dispositivo": getattr(self._impl, "dispositivo", c.local_dispositivo), "dtype": c.local_dtype,
                "tempo_carga_s": self._tempo_carga, "ultimo_erro": self._ultimo_erro, "max_new_tokens": c.local_max_new_tokens,
                "timeout_s": c.local_timeout_s, "max_chars_lote": c.local_max_chars_lote,
                "pronto": self._carregado or (dependencias_instaladas() and cache_presente(c))}


_MOTORES: dict = {}
_LOCK_MOTORES = threading.Lock()


def _chave(cfg: ConfigIA) -> tuple:
    return (cfg.local_modelo, str(cfg.local_pasta_cache), cfg.local_offline, cfg.local_dispositivo, cfg.local_dtype)


def obter_motor(cfg: ConfigIA) -> MotorLocal:
    """Um motor por configuração: o modelo é carregado uma única vez, mesmo com vários clientes/requisições."""
    with _LOCK_MOTORES:
        return _MOTORES.setdefault(_chave(cfg), MotorLocal(cfg))


def definir_motor(cfg: ConfigIA, motor: Optional[MotorLocal]) -> None:
    """Troca/remove o motor compartilhado (testes)."""
    with _LOCK_MOTORES:
        if motor is None:
            _MOTORES.pop(_chave(cfg), None)
        else:
            _MOTORES[_chave(cfg)] = motor


class ClienteLocal:
    provedor = "local"
    formato_saida = "secoes"        # modelos pequenos seguem "TÍTULO: ..." melhor que JSON estrito (ver Prompt_Engineering.md)
    condensar = True                # textos acima da capacidade passam antes por seleção extrativa de frases

    def __init__(self, cfg: ConfigIA, motor: Optional[MotorLocal] = None):
        self.cfg, self._motor = cfg, motor or obter_motor(cfg)

    @property
    def modelo(self) -> str:
        return self.cfg.local_modelo

    @property
    def max_chars_lote(self) -> int:
        return self.cfg.local_max_chars_lote

    @property
    def max_chars_trecho(self) -> int:
        return self.cfg.local_max_chars_trecho

    @property
    def max_lotes(self) -> int:
        return self.cfg.local_max_lotes

    def gerar(self, sistema: str, usuario: str, max_tokens: Optional[int] = None) -> RespostaLLM:
        n = min(max_tokens or self.cfg.local_max_new_tokens, self.cfg.local_max_new_tokens)
        inicio = time.perf_counter()
        s = self._motor.gerar([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}], n)
        texto = _THINK.sub("", s.texto)
        texto = re.sub(r"^\s*<think>.*\Z", "", texto, flags=re.DOTALL | re.IGNORECASE).strip()   # <think> sem fechamento (cortado)
        if not texto:
            raise IARespostaInvalidaError("A IA local devolveu uma resposta vazia.", sugestao="Tente de novo ou envie menos texto.")
        return RespostaLLM(texto, "local", self.modelo, s.tokens_entrada, s.tokens_saida, "stop" if s.terminou else "length",
                           1, (time.perf_counter() - inicio) * 1000.0)


def baixar_modelo_resumo(cfg: ConfigIA) -> dict:
    """Download único (com internet) do modelo de sumarização para o cache local."""
    from dataclasses import replace

    from ..llm.download import tamanho_pasta_mb
    from transformers import AutoModelForCausalLM, AutoTokenizer

    cfg = replace(cfg, local_offline=False)
    cfg.local_pasta_cache.mkdir(parents=True, exist_ok=True)
    comuns = {"cache_dir": str(cfg.local_pasta_cache)}
    t0 = time.perf_counter()
    AutoTokenizer.from_pretrained(cfg.local_modelo, **comuns)
    AutoModelForCausalLM.from_pretrained(cfg.local_modelo, **comuns)
    return {"modelo": cfg.local_modelo, "pasta": str(cfg.local_pasta_cache), "tamanho_mb": tamanho_pasta_mb(cfg.local_pasta_cache),
            "tempo_s": round(time.perf_counter() - t0, 1)}
