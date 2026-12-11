"""
Roda a IA sobre os dados do projeto e grava as evidências (saídas reais, fidelidade, tokens):
  Docs/Project/Evidencias_IA.md   e   Data/processed/ia/evidencias.json
Usa a IA LOCAL por padrão (precisa do modelo baixado: python Code/llm/baixar_modelo.py --resumo; pode levar vários minutos em CPU).
Com --provedor openai|anthropic usa a IA online (precisa de chave no .env; gera custo no provedor).

Uso (a partir da raiz):
    python Scripts/gerar_evidencias_ia.py
    python Scripts/gerar_evidencias_ia.py --comparar-prompts
    python Scripts/gerar_evidencias_ia.py --provedor anthropic
"""
import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "Code"))
from esg_core import paths  # noqa: E402
from esg_core.env import carregar_dotenv  # noqa: E402
from esg_core.ia.evidencias import coletar_evidencias, renderizar_md  # noqa: E402
from esg_core.ia.servico import ServicoIA  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--provedor", choices=["local", "openai", "anthropic"], help="padrão: o configurado (local)")
    ap.add_argument("--comparar-prompts", action="store_true", help="adiciona 2 chamadas comparando sumario_v1 × v2")
    a = ap.parse_args()
    carregar_dotenv()
    servico = ServicoIA()
    status = servico.status()
    alvo = a.provedor or status["provedor_padrao"]
    info = next(p for p in status["provedores"] if p["nome"] == alvo)
    if not info["pronto"]:
        sys.exit(f"A IA '{alvo}' não está pronta: {info['detalhe']}")
    print(f"Gerando evidências com a IA '{alvo}' ({info['modelo']}); cada item é uma geração (respostas idênticas vêm do cache)...")
    ev = coletar_evidencias(servico, a.comparar_prompts, a.provedor)
    paths.caminho_ia_dir().mkdir(parents=True, exist_ok=True)
    (paths.caminho_ia_dir() / "evidencias.json").write_text(json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")
    destino = RAIZ / "Docs" / "Project" / "Evidencias_IA.md"
    destino.write_text(renderizar_md(ev), encoding="utf-8")
    falhas = [i["nome"] for i in ev["itens"] if "erro" in i]
    print(f"OK: {destino}  ({len(ev['itens']) - len(falhas)} de {len(ev['itens'])} itens gerados)")
    for nome in falhas:
        print(f"  ✗ {nome}")
    sys.exit(1 if falhas else 0)
