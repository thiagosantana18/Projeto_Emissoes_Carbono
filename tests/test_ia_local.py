"""Testes da IA LOCAL sem baixar nenhum modelo: motor com implementação falsa e o glue do Hugging Face com torch/transformers falsos."""
import contextlib
import os
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import _setup  # noqa: F401
from esg_core.ia import errors as E
from esg_core.ia.config import MODELO_LOCAL_PADRAO, ConfigIA, carregar_config_ia
from esg_core.ia.local import ClienteLocal, MotorHF, MotorLocal, SaidaGeracao, definir_motor, obter_motor
from esg_core.llm.errors import FalhaInferenciaError, ModeloIndisponivelError, ModeloOcupadoError, TextoInvalidoError


def cfg(**kw):
    return ConfigIA(local_pasta_cache=Path(kw.pop("pasta", "/tmp/cache-inexistente")), **kw)


class ImplFalsa:
    dispositivo = "cpu"

    def __init__(self, texto="RESUMO: ok", terminou=True, atraso=0.0, erro=None, falha_carga=None, esgotado=False):
        self.texto, self.terminou, self.atraso, self.erro, self.falha_carga, self.esgotado = texto, terminou, atraso, erro, falha_carga, esgotado
        self.cargas, self.chamadas, self.liberar = 0, [], None

    def carregar(self):
        self.cargas += 1
        time.sleep(0.05)
        if self.falha_carga:
            raise self.falha_carga

    def gerar(self, mensagens, max_new_tokens, max_time_s):
        self.chamadas.append((mensagens, max_new_tokens, max_time_s))
        if self.liberar:
            self.liberar.wait(2)
        if self.atraso:
            time.sleep(self.atraso)
        if self.erro:
            raise self.erro
        return SaidaGeracao(self.texto, 321, 45, self.terminou, self.esgotado)


def cliente(impl, **kw):
    c = cfg(**kw)
    return ClienteLocal(c, MotorLocal(c, impl)), impl


class ClienteLocalTests(unittest.TestCase):
    def test_resposta_e_parametros(self):
        cli, impl = cliente(ImplFalsa("RESUMO: texto"), local_max_new_tokens=700)
        r = cli.gerar("regras", "pedido", max_tokens=3000)            # 3000 é o padrão ONLINE: a IA local limita ao seu teto
        self.assertEqual((r.texto, r.provedor, r.modelo, r.tokens_entrada, r.tokens_saida, r.motivo_fim, r.truncada),
                         ("RESUMO: texto", "local", MODELO_LOCAL_PADRAO, 321, 45, "stop", False))
        mensagens, n, tempo = impl.chamadas[0]
        self.assertEqual([m["role"] for m in mensagens], ["system", "user"])
        self.assertEqual((n, tempo), (700, 240.0))
        self.assertTrue(cli.condensar and cli.formato_saida == "secoes")
        self.assertEqual((cli.max_chars_lote, cli.max_lotes), (6000, 6))

    def test_think_removido_e_truncamento(self):
        cli, _ = cliente(ImplFalsa("<think>pensando...</think>\nRESUMO: x"))
        self.assertEqual(cli.gerar("s", "u").texto, "RESUMO: x")
        cli, _ = cliente(ImplFalsa("RESUMO: cortado", terminou=False))
        r = cli.gerar("s", "u")
        self.assertEqual((r.motivo_fim, r.truncada), ("length", True))
        cli, _ = cliente(ImplFalsa("<think>nunca termina de pensar"))
        with self.assertRaises(E.IARespostaInvalidaError):
            cli.gerar("s", "u")

    def test_erros_de_geracao(self):
        cli, _ = cliente(ImplFalsa(esgotado=True))
        with self.assertRaises(E.IATempoLimiteError) as cm:
            cli.gerar("s", "u")
        self.assertEqual(cm.exception.status_code, 504)
        cli, _ = cliente(ImplFalsa(erro=RuntimeError("falha interna")))
        with self.assertRaises(FalhaInferenciaError) as cm:
            cli.gerar("s", "u")
        self.assertIn("RuntimeError", cm.exception.mensagem)
        cli, _ = cliente(ImplFalsa(erro=MemoryError()))
        with self.assertRaises(FalhaInferenciaError) as cm:
            cli.gerar("s", "u")
        self.assertIn("bfloat16", cm.exception.sugestao)
        cli, _ = cliente(ImplFalsa(erro=TextoInvalidoError("contexto grande")))
        with self.assertRaises(TextoInvalidoError):                   # erros de domínio passam sem virar 500
            cli.gerar("s", "u")

    def test_falhas_de_carga_e_sugestoes(self):
        with mock.patch("esg_core.ia.local.dependencias_instaladas", return_value=False):
            cli, _ = cliente(ImplFalsa(falha_carga=ImportError("No module named 'torch'")))
            with self.assertRaises(ModeloIndisponivelError) as cm:
                cli.gerar("s", "u")
        self.assertEqual(cm.exception.status_code, 503)
        self.assertIn("requirements-llm", cm.exception.sugestao)
        with mock.patch("esg_core.ia.local.dependencias_instaladas", return_value=True):
            cli, _ = cliente(ImplFalsa(falha_carga=OSError("sem cache")))
            with self.assertRaises(ModeloIndisponivelError) as cm:
                cli.gerar("s", "u")
        self.assertIn(MODELO_LOCAL_PADRAO, cm.exception.mensagem)
        self.assertIn("baixar_modelo.py --resumo", cm.exception.sugestao)

    def test_espera_apos_falha_e_forcar(self):
        t = [0.0]
        impl = ImplFalsa(falha_carga=OSError("falha"))
        c = cfg(local_cooldown_s=30)
        motor = MotorLocal(c, impl, relogio=lambda: t[0])
        with self.assertRaises(ModeloIndisponivelError):
            motor.carregar()
        with self.assertRaises(ModeloIndisponivelError) as cm:         # dentro da espera: nem tenta de novo
            motor.carregar()
        self.assertEqual(impl.cargas, 1)
        self.assertGreaterEqual(cm.exception.retry_after, 1)
        impl.falha_carga = None
        motor.carregar(forcar=True)
        self.assertEqual((impl.cargas, motor.status()["carregado"], motor.status()["ultimo_erro"]), (2, True, None))

    def test_carga_concorrente_uma_vez(self):
        impl = ImplFalsa()
        motor = MotorLocal(cfg(), impl)
        ts = [threading.Thread(target=motor.carregar) for _ in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(impl.cargas, 1)

    def test_fila_limitada_devolve_ocupado(self):
        impl = ImplFalsa()
        impl.liberar = threading.Event()
        cli, _ = cliente(impl, local_max_pendentes=1)
        t = threading.Thread(target=lambda: cli.gerar("s", "u"))
        t.start()
        time.sleep(0.2)                                                # a primeira geração está em andamento
        with self.assertRaises(ModeloOcupadoError) as cm:
            cli.gerar("s", "u")
        self.assertEqual((cm.exception.status_code, cm.exception.retry_after), (429, 15))
        impl.liberar.set()
        t.join()
        self.assertEqual(cli.gerar("s", "u").texto, "RESUMO: ok")      # depois de liberar, volta a funcionar

    def test_motor_compartilhado_e_status(self):
        c = cfg(local_modelo="x/y")
        definir_motor(c, None)
        m1, m2 = obter_motor(c), obter_motor(cfg(local_modelo="x/y"))
        self.assertIs(m1, m2)                                          # vários clientes/requisições, UMA carga do modelo
        self.assertIsNot(m1, obter_motor(cfg(local_modelo="z/w")))
        st = MotorLocal(c, ImplFalsa()).status()
        for k in ("modelo", "carregado", "dependencias_instaladas", "cache_presente", "offline", "dispositivo", "pronto", "max_new_tokens", "timeout_s"):
            self.assertIn(k, st)
        self.assertEqual((st["modelo"], st["offline"], st["carregado"]), ("x/y", True, False))
        definir_motor(c, None)

    def test_config_por_ambiente(self):
        env = {"ESG_LOCAL_MODEL": "Qwen/Qwen3-0.6B", "ESG_LOCAL_OFFLINE": "0", "ESG_LOCAL_DEVICE": "AUTO", "ESG_LOCAL_DTYPE": "bfloat16",
               "ESG_LOCAL_THREADS": "2", "ESG_LOCAL_MAX_NEW_TOKENS": "10", "ESG_LOCAL_TIMEOUT": "abc", "ESG_IA_PROVIDER": "local"}
        with mock.patch.dict(os.environ, env):
            c = carregar_config_ia()
        self.assertEqual((c.local_modelo, c.local_offline, c.local_dispositivo, c.local_dtype, c.local_threads), ("Qwen/Qwen3-0.6B", False, "auto", "bfloat16", 2))
        self.assertEqual((c.local_max_new_tokens, c.local_timeout_s, c.provedor_padrao), (64, 240.0, "local"))
        with mock.patch.dict(os.environ, {"ESG_LOCAL_DTYPE": "int4", "ESG_LOCAL_DEVICE": "tpu", "ESG_IA_PROVIDER": "xyz"}):
            c = carregar_config_ia()
        self.assertEqual((c.local_dtype, c.local_dispositivo, c.provedor_padrao), ("float32", "cpu", "local"))


# ------------------------------------------------------------------ glue do Hugging Face com módulos FALSOS
class Tensor:
    def __init__(self, dados):
        self.dados = dados

    @property
    def shape(self):
        return (len(self.dados), len(self.dados[0]))

    def __getitem__(self, i):
        v = self.dados[i]
        return Tensor(v) if isinstance(v, list) and v and isinstance(v[0], list) else Lista(v)

    def to(self, device):
        self.device = device
        return self


class Lista(list):
    """Imita um tensor 1-D: fatiar continua devolvendo 'tensor' (com .tolist())."""

    def __getitem__(self, i):
        v = list.__getitem__(self, i)
        return Lista(v) if isinstance(i, slice) else v

    def tolist(self):
        return list(self)


class Mundo:
    """Registra tudo o que o motor pede ao 'transformers' e ao 'torch' falsos."""

    def __init__(self, ids_entrada=(1, 2, 3), ids_saida=(10, 11, 99), eos=(99, 98), cuda=False, atraso=0.0, template_falha=False):
        self.ids_entrada, self.ids_saida, self.eos, self.cuda, self.atraso, self.template_falha = list(ids_entrada), list(ids_saida), eos, cuda, atraso, template_falha
        self.reg = {"tok": None, "modelo": None, "to": None, "eval": 0, "gen": None, "threads": None, "prompt": None}
        mundo = self

        class Tok:
            pad_token_id, eos_token_id = None, 99

            def apply_chat_template(self, mensagens, tokenize, add_generation_prompt, **kw):
                if mundo.template_falha:
                    raise ValueError("sem template")
                mundo.reg["template"] = kw
                mundo.reg["prompt"] = "TEMPLATE"
                return "TEMPLATE"

            def __call__(self, textos, return_tensors):
                mundo.reg["prompt_enviado"] = textos[0]
                return {"input_ids": Tensor([mundo.ids_entrada]), "attention_mask": Tensor([[1] * len(mundo.ids_entrada)])}

            def decode(self, ids, skip_special_tokens):
                return "".join(chr(64 + i % 26) for i in ids if i not in mundo.eos)

        class Modelo:
            generation_config = types.SimpleNamespace(eos_token_id=list(mundo.eos))

            def to(self, device, dtype):
                mundo.reg["to"] = (device, dtype)
                return self

            def eval(self):
                mundo.reg["eval"] += 1

            def generate(self, **kw):
                mundo.reg["gen"] = kw
                time.sleep(mundo.atraso)
                return Tensor([mundo.ids_entrada + mundo.ids_saida])

        class AutoTok:
            @staticmethod
            def from_pretrained(nome, **kw):
                mundo.reg["tok"] = (nome, kw)
                return Tok()

        class AutoModelo:
            @staticmethod
            def from_pretrained(nome, **kw):
                mundo.reg["modelo"] = (nome, kw)
                return Modelo()

        torch = types.ModuleType("torch")
        torch.float32, torch.bfloat16, torch.float16 = "f32", "bf16", "f16"
        torch.cuda = types.SimpleNamespace(is_available=lambda: mundo.cuda)
        torch.no_grad = contextlib.nullcontext
        torch.set_num_threads = lambda n: mundo.reg.__setitem__("threads", n)
        tr = types.ModuleType("transformers")
        tr.AutoTokenizer, tr.AutoModelForCausalLM = AutoTok, AutoModelo
        self.modulos = {"torch": torch, "transformers": tr}


class MotorHFTests(unittest.TestCase):
    def usar(self, mundo, **kw):
        patcher = mock.patch.dict(sys.modules, mundo.modulos)
        patcher.start()
        self.addCleanup(patcher.stop)
        m = MotorHF(cfg(**kw))
        m.carregar()
        return m

    def test_carga_offline_no_cache_e_dtype_explicito(self):
        w = Mundo()
        m = self.usar(w, pasta="/tmp/meu-cache", local_threads=2)
        nome, kw = w.reg["modelo"]
        self.assertEqual((nome, kw["cache_dir"], kw["local_files_only"]), (MODELO_LOCAL_PADRAO, "/tmp/meu-cache", True))
        self.assertEqual(w.reg["tok"][1], kw)                           # tokenizador e modelo leem do mesmo cache, offline
        self.assertEqual((w.reg["to"], w.reg["eval"], w.reg["threads"]), (("cpu", "f32"), 1, 2))
        self.assertEqual(m.dispositivo, "cpu")

    def test_dtype_e_dispositivo(self):
        w = Mundo()
        self.usar(w, local_dtype="bfloat16")
        self.assertEqual(w.reg["to"], ("cpu", "bf16"))
        w = Mundo()
        self.usar(w, local_dtype="float16")                             # float16 em CPU vira float32
        self.assertEqual(w.reg["to"], ("cpu", "f32"))
        w = Mundo(cuda=True)
        self.usar(w, local_dispositivo="auto", local_dtype="float16")
        self.assertEqual(w.reg["to"], ("cuda", "f16"))
        w = Mundo(cuda=True)
        self.usar(w, local_dispositivo="cpu")                           # pedido explícito de CPU vence
        self.assertEqual(w.reg["to"][0], "cpu")

    def test_geracao_e_parametros(self):
        w = Mundo()
        m = self.usar(w)
        s = m.gerar([{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], 300, 120.0)
        g = w.reg["gen"]
        self.assertEqual((g["max_new_tokens"], g["do_sample"], g["max_time"], g["repetition_penalty"]), (300, False, 120.0, 1.05))
        self.assertEqual((g["temperature"], g["top_p"], g["top_k"], g["pad_token_id"]), (None, None, None, 99))   # pad cai para EOS
        self.assertFalse(w.reg["template"]["enable_thinking"])           # Qwen3: sem "pensar" em voz alta
        self.assertEqual((s.tokens_entrada, s.tokens_saida, s.terminou, s.tempo_esgotado), (3, 3, True, False))
        self.assertEqual(s.texto, "JK")                                  # tokens de fim removidos; só a parte NOVA é decodificada

    def test_sem_eos_e_tempo(self):
        w = Mundo(ids_saida=(10, 11, 12))
        s = self.usar(w).gerar([], 300, 600.0)
        self.assertFalse(s.terminou)
        self.assertFalse(s.tempo_esgotado)                               # parou antes do tempo e sem EOS: não é timeout
        w = Mundo(ids_saida=(10, 11, 12), atraso=0.05)
        s = self.usar(w).gerar([], 300, 0.05)
        self.assertTrue(s.tempo_esgotado)                                # estourou max_time sem terminar
        w = Mundo(ids_saida=[1] * 5)
        s = self.usar(w).gerar([], 5, 600.0)
        self.assertFalse(s.tempo_esgotado)                               # atingiu max_new_tokens: truncada por tamanho, não por tempo

    def test_contexto_excedido(self):
        w = Mundo(ids_entrada=range(50))
        m = self.usar(w, local_max_contexto=40)
        with self.assertRaises(TextoInvalidoError) as cm:
            m.gerar([], 100, 10.0)
        self.assertIn("50 tokens", cm.exception.mensagem)
        self.assertIsNone(w.reg["gen"])                                  # nem chegou a gerar

    def test_modelo_sem_template_de_chat(self):
        w = Mundo(template_falha=True)
        self.usar(w).gerar([{"role": "system", "content": "regras"}, {"role": "user", "content": "pedido"}], 50, 10.0)
        self.assertIn("system: regras", w.reg["prompt_enviado"])
        self.assertTrue(w.reg["prompt_enviado"].endswith("assistant:"))

    def test_sem_torch_vira_erro_claro_pelo_motor_local(self):
        with mock.patch.dict(sys.modules, {"torch": None}):               # None em sys.modules => ImportError
            motor = MotorLocal(cfg(), MotorHF(cfg()))
            with self.assertRaises(ModeloIndisponivelError) as cm:
                motor.carregar()
        self.assertIn("ausentes", cm.exception.mensagem)


if __name__ == "__main__":
    unittest.main()
