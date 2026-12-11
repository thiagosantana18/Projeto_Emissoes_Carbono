"""
Fluxo completo da IA LOCAL sobre os DADOS REAIS coletados do projeto (manchetes de notícias ESG e texto dos ODS 12/13), com um motor
SIMULADO no lugar do modelo: valida prompts compactos, lotes/map-reduce, seleção extrativa, leitor de seções, fidelidade, cache e auditoria.
(O comportamento do modelo real é verificado por Code/llm/verificar_ia_local.py na máquina do usuário.)
"""
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import _setup  # noqa: F401
from esg_core import data_access as da, paths
from esg_core.ia import errors as E
from esg_core.ia.config import ConfigIA
from esg_core.ia.controle import AuditoriaIA, CacheIA, LimiteUso
from esg_core.ia.local import MotorLocal, SaidaGeracao, definir_motor
from esg_core.ia.servico import ServicoIA
from esg_core.ia.sumarizacao import condensar_extrativo, sumarizar_documentos
from esg_core.llm.errors import ModeloIndisponivelError
from ia_helpers import ClienteFalso
from esg_core.ia.provedores import RespostaLLM

RAIZ = Path(__file__).resolve().parents[1]


def primeira_frase(t, n=220):
    return re.split(r"(?<=[.!?])\s+", t.strip())[0][:n]


class MotorSimulado:
    """Imita um modelo pequeno bem-comportado: lê os documentos do prompt e responde no formato por seções, copiando números das fontes."""
    dispositivo = "cpu"

    def __init__(self, saida_fixa=None, erro=None, falha_carga=None):
        self.prompts, self.saida_fixa, self.erro, self.falha_carga = [], saida_fixa, erro, falha_carga

    def carregar(self):
        if self.falha_carga:
            raise self.falha_carga

    def gerar(self, mensagens, max_new_tokens, max_time_s):
        u = mensagens[1]["content"]
        self.prompts.append(u)
        if self.erro:
            raise self.erro
        if self.saida_fixa is not None:
            return SaidaGeracao(self.saida_fixa, len(u) // 4, len(self.saida_fixa) // 4, True)
        docs = re.findall(r'<documento id="([^"]+)"[^>]*>\n(.*?)\n</documento>', u, re.S)
        if "Pergunta do gestor" in u:
            i, t = docs[0]
            texto = f"RESPOSTA: {primeira_frase(t)} ({i})\nCONFIANÇA: média\nFONTES: {i}\nLACUNAS:\n- detalhes não informados"
        elif "Gere insights" in u:
            total = next(l for l in docs[0][1].splitlines() if l.startswith("Emissão total"))
            texto = (f"DESTAQUES:\n- Total do período: {total} (E1)\nRISCOS:\n- (alta) Concentração em poucas fontes\n"
                     "RECOMENDAÇÕES:\n- (alta) Priorizar a maior fonte — ver E1 — impacto: redução de emissões — ODS 13\nALERTAS DE DADOS:\n- Dados sintéticos.\nFONTES: E1")
        elif "RESUMO PARCIAL" in u:
            i, t = docs[0]
            texto = f"RESUMO PARCIAL: {primeira_frase(t)} ({i})\nPONTOS-CHAVE:\n- {primeira_frase(t)} ({i})\nFONTES: {', '.join(x for x, _ in docs)}"
        else:
            texto = ("RESUMO: " + " ".join(f"{primeira_frase(t)} ({i})" for i, t in docs[:2]) + "\nPONTOS-CHAVE:\n"
                     + "\n".join(f"- {primeira_frase(t)} ({i})" for i, t in docs[:4]) + "\nLACUNAS:\n- Custos não informados.\nFONTES: " + ", ".join(i for i, _ in docs))
        return SaidaGeracao(texto, len(u) // 4, len(texto) // 4, True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        shutil.copytree(RAIZ / "Data", Path(self.tmp.name) / "Data")           # DADOS REAIS do projeto
        os.environ["ESG_DATA_DIR"] = str(Path(self.tmp.name) / "Data")
        self.cfg = ConfigIA(provedor_padrao="local", local_pasta_cache=Path(self.tmp.name) / "hf", max_chamadas_hora=1)
        self.servicos = []

    def tearDown(self):
        definir_motor(self.cfg, None)
        os.environ.pop("ESG_DATA_DIR", None)
        self.tmp.cleanup()

    def servico(self, motor=None):
        self.motor = motor or MotorSimulado()
        definir_motor(self.cfg, MotorLocal(self.cfg, self.motor))
        return ServicoIA(self.cfg, cache=CacheIA(paths.caminho_ia_cache_dir()), auditoria=AuditoriaIA(paths.caminho_ia_dir() / "h.jsonl"),
                         limite=LimiteUso(1))             # teto de 1 chamada/hora: NÃO deve afetar a IA local


class FluxoRealTests(Base):
    def test_dados_reais_estao_presentes(self):
        self.assertGreaterEqual(len(da.carregar_corpus()), 20)
        self.assertGreaterEqual(len(da.carregar_ods()), 5)

    def test_resumo_das_manchetes_reais(self):
        s = self.servico()
        r = s.sumarizar_corpus(tipo="noticia", limite=15)
        self.assertEqual((r["provedor"], r["modelo"], r["metodo"], r["versao_prompt"]), ("local", "Qwen/Qwen2.5-0.5B-Instruct", "direto", "sumario_v2-secoes"))
        self.assertEqual(r["n_documentos"], 15)
        self.assertTrue(r["resumo"]["resumo_executivo"] and r["resumo"]["pontos_chave"])
        self.assertTrue(r["fidelidade"]["ok"], r["fidelidade"])
        self.assertTrue(all(f["url"] for f in r["fontes"]))                      # rastreabilidade preservada
        self.assertLess(len(self.motor.prompts[0]), 6000)                        # prompt compacto: cabe em modelo pequeno
        self.assertIn("RESUMO:", self.motor.prompts[0])
        self.assertNotIn('"resumo_executivo"', self.motor.prompts[0])            # nada de JSON no prompt da IA local

    def test_resumo_dos_odS_reais_e_cache_sem_limite(self):
        s = self.servico()
        r1 = s.sumarizar_corpus(tipo="ods_trecho")
        r2 = s.sumarizar_corpus(tipo="ods_trecho")                                # cache: o motor não é chamado de novo
        self.assertEqual((r1["cache"], r2["cache"], len(self.motor.prompts)), (False, True, 1))
        for _ in range(3):                                                        # várias gerações seguidas: sem teto (a IA local não cobra)
            s.sumarizar_corpus(tipo="noticia", limite=3 + _)
        self.assertEqual(len(self.motor.prompts), 4)
        h = s.historico()
        self.assertEqual((h[-1]["tipo"], h[-1]["provedor"], h[-1]["cache"]), ("sumario_corpus", "local", False))

    def test_relatorio_longo_condensa_e_usa_map_reduce_com_lotes_pequenos(self):
        s = self.servico()
        ods = " ".join(da.carregar_ods()["trecho"].astype(str))
        noticias = ". ".join(da.carregar_noticias(preencher_data=False)["titulo"].astype(str))
        longo = "\n\n".join(f"Seção {i}. {ods} Contexto {i}: {noticias}." for i in range(1, 16))
        self.assertGreater(len(longo), 30000)
        r = s.sumarizar_texto(longo, titulo="Relatório de sustentabilidade", usar_cache=False)
        self.assertEqual(r["metodo"], "map_reduce")
        self.assertEqual(r["n_chamadas"], r["n_lotes"] + 1)
        self.assertTrue(any("Texto grande" in a for a in r["avisos"]))
        self.assertLessEqual(max(len(p) for p in self.motor.prompts), 6000 + 2500)   # nenhuma chamada passa da capacidade do modelo
        self.assertTrue(r["resumo"]["resumo_executivo"])
        self.assertTrue(r["fontes"][0]["titulo"].startswith("Relatório de sustentabilidade — parte 1/"))

    def test_perguntas_com_e_sem_base(self):
        s = self.servico()
        r = s.perguntar("O que diz a meta 13.2 sobre integrar medidas da mudança do clima ao planejamento?")
        self.assertTrue(r["chamou_llm"])
        self.assertEqual(r["confianca"], "media")
        self.assertIn("13.2", r["resposta"])
        self.assertTrue(r["fidelidade"]["ok"], r["fidelidade"])
        self.assertEqual(r["versao_prompt"], "qa_v1-secoes")
        n = len(self.motor.prompts)
        r2 = s.perguntar("receita de bolo de cenoura xyz")
        self.assertEqual((r2["chamou_llm"], len(self.motor.prompts)), (False, n))   # sem base: o modelo nem é chamado

    def test_insights_sobre_emissoes_reais(self):
        s = self.servico()
        r = s.insights_emissoes(foco="reduzir o diesel")
        self.assertTrue(r["fidelidade"]["ok"], r["fidelidade"])
        self.assertEqual(r["versao_prompt"], "insights_v1-secoes")
        p = self.motor.prompts[0]
        for trecho in ("Previsão de emissões", "reduzir o diesel", "Diesel (frota)", "DESTAQUES:"):
            self.assertIn(trecho, p)
        self.assertEqual(r["insights"]["recomendacoes"][0]["ods"], "13")

    def test_modelo_fora_do_formato_nao_derruba_e_avisa(self):
        s = self.servico(MotorSimulado(saida_fixa="As notícias tratam de emissões e metas de carbono de várias empresas brasileiras."))
        r = s.sumarizar_corpus(tipo="noticia", limite=5)
        self.assertIn("metas de carbono", r["resumo"]["resumo_executivo"])
        self.assertTrue(any("fora do formato" in a for a in r["avisos"]))
        self.assertEqual(r["resumo"]["pontos_chave"], [])

    def test_numero_inventado_e_sinalizado_e_nao_cacheado(self):
        s = self.servico(MotorSimulado(saida_fixa="RESUMO: As emissões caíram 77% em 2031 (d1).\nFONTES: d1"))
        r = s.sumarizar_corpus(tipo="noticia", limite=5)
        self.assertFalse(r["fidelidade"]["ok"])
        self.assertEqual(sorted(r["fidelidade"]["numeros_nao_encontrados"]), ["2031", "77"])
        s.sumarizar_corpus(tipo="noticia", limite=5)
        self.assertEqual(len(self.motor.prompts), 2)                              # saída suspeita não foi congelada no cache

    def test_modelo_indisponivel_e_timeout_viram_erros_claros(self):
        s = self.servico(MotorSimulado(falha_carga=ImportError("No module named 'torch'")))
        with self.assertRaises(ModeloIndisponivelError) as cm:
            s.sumarizar_corpus(tipo="noticia", limite=3)
        self.assertEqual(cm.exception.status_code, 503)
        self.assertEqual(s.historico(), [])                                        # nada foi registrado como geração
        s = self.servico(MotorSimulado(erro=TimeoutError()))
        with self.assertRaises(E.ErroLLM):
            s.sumarizar_corpus(tipo="noticia", limite=3)


class CapacidadeTests(unittest.TestCase):
    def test_condensar_extrativo(self):
        frases = [f"A empresa reduziu as emissões de carbono do diesel no trimestre {i}." for i in range(1, 40)] + ["Ruído sem relação alguma com o tema aqui presente."]
        texto = " ".join(frases)
        c = condensar_extrativo(texto, 600)
        self.assertLessEqual(len(c), 600)
        self.assertNotIn("Ruído", c)                                               # descarta o que menos representa o texto
        self.assertEqual(condensar_extrativo("curto", 600), "curto")
        self.assertEqual(len(condensar_extrativo("sem pontuacao " * 200, 100)), 100)
        idx = [int(re.search(r"trimestre (\d+)", f).group(1)) for f in re.split(r"(?<=\.)\s+", c)]
        self.assertEqual(idx, sorted(idx))                                         # ordem original preservada

    def test_limites_vem_do_cliente(self):
        class Pequeno(ClienteFalso):
            max_chars_lote, max_lotes, formato_saida = 400, 2, "secoes"
        docs = [{"doc_id": str(i), "texto": "palavra " * 40} for i in range(6)]    # 6 × ~320 caracteres => 6 lotes > máximo 2
        with self.assertRaises(E.TextoInvalidoError) as cm:
            sumarizar_documentos(Pequeno(), docs)
        self.assertIn("máximo 2", cm.exception.mensagem)

    def test_prompt_v1_continua_texto_livre_na_ia_local(self):
        class Local(ClienteFalso):
            formato_saida = "secoes"
        c = Local("A Vivo reduziu 91% das emissões.")
        r = sumarizar_documentos(c, [{"doc_id": "a", "texto": "A Vivo reduziu 91% das emissões e antecipou 2035."}], versao="sumario_v1")
        self.assertEqual((r["versao_prompt"], r["resumo"]["resumo_executivo"]), ("sumario_v1", "A Vivo reduziu 91% das emissões."))
        self.assertNotIn("RESUMO:", c.chamadas[0]["usuario"])


if __name__ == "__main__":
    unittest.main()
