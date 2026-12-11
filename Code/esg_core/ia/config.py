"""
Configuração da IA (local por padrão; online opcional), lida de variáveis de ambiente / .env (ver .env.example).
Chaves de provedores online nunca aparecem em repr/logs.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..llm.config import carregar_config as _config_llm

log = logging.getLogger("esg.ia")

PROVEDORES = ("local", "openai", "anthropic")
MODELO_LOCAL_PADRAO = "Qwen/Qwen2.5-0.5B-Instruct"     # escolha documentada em Docs/Project/LLM_Model_Selection.md
OPENAI_URL_PADRAO = "https://api.openai.com/v1"
ANTHROPIC_URL_PADRAO = "https://api.anthropic.com"


@dataclass(frozen=True)
class ConfigIA:
    provedor_padrao: str = "local"
    # ---- IA LOCAL (padrão): modelo generativo pequeno rodando no próprio computador
    local_modelo: str = MODELO_LOCAL_PADRAO
    local_pasta_cache: Path = Path("Models/hf_cache")
    local_offline: bool = True              # True: nunca baixa durante uma requisição
    local_dispositivo: str = "cpu"          # cpu | cuda | auto
    local_dtype: str = "float32"            # float32 (qualquer CPU) | bfloat16 (metade da memória) | float16 (só GPU)
    local_threads: Optional[int] = None     # limite de threads da CPU (ex.: 2 em máquina modesta)
    local_max_new_tokens: int = 700         # tamanho máximo da resposta de cada chamada
    local_timeout_s: float = 240.0          # tempo máximo de UMA geração
    local_max_contexto: int = 6144          # tokens de entrada aceitos por chamada
    local_max_chars_lote: int = 6000        # texto por chamada (modelos pequenos: lotes menores → map-reduce)
    local_max_chars_trecho: int = 3000
    local_max_lotes: int = 6
    local_max_pendentes: int = 3            # gerações aguardando (excesso → 429)
    local_cooldown_s: float = 30.0          # espera após falha de carga
    # ---- IA ONLINE (opcional)
    openai_chave: Optional[str] = field(default=None, repr=False)
    openai_modelo: str = "gpt-5-mini"
    openai_base_url: str = OPENAI_URL_PADRAO
    anthropic_chave: Optional[str] = field(default=None, repr=False)
    anthropic_modelo: str = "claude-haiku-5-5"
    anthropic_base_url: str = ANTHROPIC_URL_PADRAO
    timeout_s: float = 90.0
    max_tokens: int = 3000                  # online: modelos de raciocínio gastam tokens "invisíveis"
    temperatura: Optional[float] = None
    retentativas: int = 2
    # ---- comum
    max_chars_entrada: int = 60000
    max_chamadas_hora: int = 60             # teto de chamadas ONLINE por hora (controle de custo)
    max_docs: int = 40
    cache_ativo: bool = True

    def openai_local(self) -> bool:
        """True se a URL base não é a da OpenAI (ex.: Ollama/LM Studio): nesse caso a chave é opcional."""
        return self.openai_base_url.rstrip("/") != OPENAI_URL_PADRAO

    def configurado(self, provedor: str) -> bool:
        if provedor == "local":
            return True                     # não precisa de chave; "pronto" depende de dependências + modelo baixado
        if provedor == "openai":
            return bool(self.openai_chave) or self.openai_local()
        if provedor == "anthropic":
            return bool(self.anthropic_chave)
        return False

    def modelo(self, provedor: str) -> str:
        return {"local": self.local_modelo, "openai": self.openai_modelo}.get(provedor, self.anthropic_modelo)

    def provedor_efetivo(self, preferido: Optional[str] = None) -> str:
        """O pedido explícito vence; senão vale o padrão do servidor (sem trocar de provedor às escondidas)."""
        return preferido or self.provedor_padrao


def _num(nome: str, padrao, tipo):
    v = os.environ.get(nome)
    if v is None or v.strip() == "":
        return padrao
    try:
        return tipo(v)
    except ValueError:
        log.warning("Valor inválido em %s; usando o padrão.", nome)
        return padrao


def _bool(nome: str, padrao: bool) -> bool:
    v = os.environ.get(nome)
    return padrao if v is None else v.strip().lower() in {"1", "true", "sim", "yes", "on"}


def carregar_config_ia() -> ConfigIA:
    e = os.environ
    prov = e.get("ESG_IA_PROVIDER", "local").strip().lower()
    dispositivo = e.get("ESG_LOCAL_DEVICE", "cpu").strip().lower()
    dtype = e.get("ESG_LOCAL_DTYPE", "float32").strip().lower()
    threads = _num("ESG_LOCAL_THREADS", None, int)
    return ConfigIA(
        provedor_padrao=prov if prov in PROVEDORES else "local",
        local_modelo=e.get("ESG_LOCAL_MODEL", MODELO_LOCAL_PADRAO).strip() or MODELO_LOCAL_PADRAO,
        local_pasta_cache=_config_llm().pasta_cache,
        local_offline=_bool("ESG_LOCAL_OFFLINE", True),
        local_dispositivo=dispositivo if dispositivo in {"cpu", "cuda", "auto"} else "cpu",
        local_dtype=dtype if dtype in {"float32", "bfloat16", "float16"} else "float32",
        local_threads=threads if threads and threads > 0 else None,
        local_max_new_tokens=max(64, _num("ESG_LOCAL_MAX_NEW_TOKENS", 700, int)),
        local_timeout_s=_num("ESG_LOCAL_TIMEOUT", 240.0, float),
        local_max_contexto=_num("ESG_LOCAL_MAX_CONTEXTO", 6144, int),
        local_max_chars_lote=max(1000, _num("ESG_LOCAL_MAX_CHARS_LOTE", 6000, int)),
        local_max_chars_trecho=max(500, _num("ESG_LOCAL_MAX_CHARS_TRECHO", 3000, int)),
        local_max_lotes=max(1, _num("ESG_LOCAL_MAX_LOTES", 6, int)),
        local_max_pendentes=max(1, _num("ESG_LOCAL_MAX_PENDENTES", 3, int)),
        openai_chave=(e.get("OPENAI_API_KEY") or "").strip() or None,
        openai_modelo=e.get("ESG_OPENAI_MODEL", "gpt-5-mini").strip() or "gpt-5-mini",
        openai_base_url=(e.get("ESG_OPENAI_BASE_URL") or OPENAI_URL_PADRAO).strip(),
        anthropic_chave=(e.get("ANTHROPIC_API_KEY") or "").strip() or None,
        anthropic_modelo=e.get("ESG_ANTHROPIC_MODEL", "claude-haiku-5-5").strip() or "claude-haiku-5-5",
        anthropic_base_url=(e.get("ESG_ANTHROPIC_BASE_URL") or ANTHROPIC_URL_PADRAO).strip(),
        timeout_s=_num("ESG_IA_TIMEOUT", 90.0, float),
        max_tokens=max(256, _num("ESG_IA_MAX_TOKENS", 3000, int)),
        temperatura=_num("ESG_IA_TEMPERATURA", None, float),
        retentativas=max(0, _num("ESG_IA_RETENTATIVAS", 2, int)),
        max_chars_entrada=_num("ESG_IA_MAX_CHARS", 60000, int),
        max_chamadas_hora=max(1, _num("ESG_IA_MAX_CHAMADAS_HORA", 60, int)),
        max_docs=_num("ESG_IA_MAX_DOCS", 40, int),
        cache_ativo=_bool("ESG_IA_CACHE", True),
    )
