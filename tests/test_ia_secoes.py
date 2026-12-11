"""Leitor do formato por seções: precisa tolerar a saída 'suja' típica de modelos pequenos e NUNCA falhar por formato."""
import unittest

import _setup  # noqa: F401
from esg_core.ia.insights import validar_insights
from esg_core.ia.secoes import dividir, parse_insights, parse_parcial, parse_qa, parse_sumario
from esg_core.ia.sumarizacao import validar_sumario

BEM_FORMADO = """RESUMO: A Vivo reduziu 91% das emissões e antecipou a neutralidade para 2035 (d1). O custo não é informado.
PONTOS-CHAVE:
- Redução de 91% nas emissões (d1)
- Neutralidade climática em 2035 (d1)
RISCOS E OPORTUNIDADES:
- risco: meta depende de energia renovável (d1)
- oportunidade: reputação ESG (d2)
RECOMENDAÇÕES:
- Acompanhar a meta de 2035 — foi anunciada pela empresa (ODS 13)
LACUNAS:
- O custo da redução não é informado.
FONTES: d1, d2"""

SUJO = """Claro! Aqui está o resumo:

**Resumo:** A Vivo reduziu 91% das emissões (D1).

## Pontos-chave
1. Redução de 91% (d1)
2) Meta de 2035 (d1)

**Riscos e Oportunidades:**
* Oportunidade - neutralidade em 2035 (d1)

Recomendações:
• Acompanhar a meta — foi anunciada (ODS 12)

Espero ter ajudado!"""


class SecoesTests(unittest.TestCase):
    def test_bem_formado(self):
        d = parse_sumario(BEM_FORMADO)
        self.assertEqual(d["_avisos"], [])
        self.assertIn("91%", d["resumo_executivo"])
        self.assertEqual(len(d["pontos_chave"]), 2)
        self.assertEqual([r["tipo"] for r in d["riscos_e_oportunidades"]], ["risco", "oportunidade"])
        self.assertEqual(d["riscos_e_oportunidades"][0]["fontes"], ["d1"])
        self.assertEqual((d["recomendacoes"][0]["acao"], d["recomendacoes"][0]["ods"]), ("Acompanhar a meta de 2035", "13"))
        self.assertEqual(d["lacunas"], ["O custo da redução não é informado."])
        self.assertEqual(d["fontes_citadas"], ["d1", "d2"])

    def test_saida_suja_negrito_markdown_numeracao_maiusculas(self):
        d = parse_sumario(SUJO)
        self.assertEqual(d["resumo_executivo"], "A Vivo reduziu 91% das emissões (D1).")
        self.assertEqual(d["pontos_chave"], ["Redução de 91% (d1)", "Meta de 2035 (d1)"])
        self.assertEqual(d["riscos_e_oportunidades"][0]["tipo"], "oportunidade")
        self.assertEqual(d["recomendacoes"][0]["ods"], "12")
        self.assertEqual(d["fontes_citadas"], ["d1"])                      # "D1" e "d1" viram o mesmo id; preâmbulo/epílogo ignorados
        validar_sumario(dict(d))                                           # compatível com o validador do formato JSON

    def test_sem_resumo_ou_sem_formato_nao_falha(self):
        d = parse_sumario("PONTOS-CHAVE:\n- Fato A (d1)\n- Fato B (d1)")
        self.assertEqual(d["resumo_executivo"], "Fato A (d1) Fato B (d1)")
        self.assertTrue(d["_avisos"])
        d = parse_sumario("O texto fala de emissões e metas, sem seguir o formato pedido.")
        self.assertIn("sem seguir o formato", d["resumo_executivo"])
        self.assertIn("fora do formato", d["_avisos"][0])
        self.assertEqual((d["pontos_chave"], d["recomendacoes"]), ([], []))
        validar_sumario(dict(d))

    def test_frase_comum_nao_vira_titulo(self):
        s = dividir("Resumo do relatório é positivo.\nRESUMO: texto de verdade")
        self.assertEqual(list(s), ["RESUMO"])
        self.assertEqual(s["RESUMO"], ["texto de verdade"])                # a primeira linha (sem dois-pontos) é preâmbulo

    def test_parcial(self):
        d = parse_parcial("RESUMO PARCIAL: Síntese do lote com 91% (d1).\nPONTOS-CHAVE:\n- Ponto (d2)\nFONTES: d1")
        self.assertEqual((d["resumo_parcial"], d["pontos_chave"], d["fontes"]), ("Síntese do lote com 91% (d1).", ["Ponto (d2)"], ["d1", "d2"]))
        self.assertTrue(parse_parcial("só texto solto")["_avisos"])

    def test_qa(self):
        d = parse_qa("RESPOSTA: O diesel é a maior fonte (d1).\nCONFIANÇA: média\nFONTES: d1\nLACUNAS:\n- Falta o detalhe por unidade")
        self.assertEqual((d["confianca"], d["fontes_citadas"], d["lacunas"]), ("media", ["d1"], ["Falta o detalhe por unidade"]))
        self.assertEqual(parse_qa("Não sei.")["confianca"], "baixa")
        self.assertEqual(parse_qa("RESPOSTA: x\nCONFIANÇA: ALTA")["confianca"], "alta")

    def test_insights(self):
        d = parse_insights("""DESTAQUES:
- Diesel lidera: responde por 57,6% do total (E1)
RISCOS:
- (alta) Concentração em uma única fonte
RECOMENDAÇÕES:
- (alta) Priorizar a frota a diesel — é a maior fonte (E1) — impacto: redução relevante — ODS 13
- (média) Monitorar a sazonalidade
ALERTAS DE DADOS:
- Dados sintéticos
FONTES: E1, E2""")
        self.assertEqual(d["destaques"][0], {"titulo": "Diesel lidera", "detalhe": "responde por 57,6% do total (E1)"})
        self.assertEqual(d["riscos"], [{"descricao": "Concentração em uma única fonte", "gravidade": "alta"}])
        r0 = d["recomendacoes"][0]
        self.assertEqual((r0["prioridade"], r0["ods"], r0["impacto_esperado"]), ("alta", "13", "redução relevante"))
        self.assertEqual(d["recomendacoes"][1]["prioridade"], "media")
        self.assertEqual((d["alertas_de_dados"], d["fontes_citadas"]), (["Dados sintéticos"], ["E1", "E2"]))
        validar_insights(dict(d))
        fora = parse_insights("Apenas um parágrafo livre com E1 citado.")
        self.assertTrue(fora["_avisos"])
        self.assertEqual(fora["fontes_citadas"], ["E1"])
        validar_insights(dict(fora))


if __name__ == "__main__":
    unittest.main()
