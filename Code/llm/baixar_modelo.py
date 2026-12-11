"""
Baixa os modelos locais para o cache (Models/hf_cache). Execute UMA vez, com internet. Depois disso tudo roda offline.

  --resumo       IA local de resumos, perguntas e insights  (Qwen/Qwen2.5-0.5B-Instruct, ~1 GB)
  --sentimento   modelo de sentimento                       (DistilBERT multilíngue, ~0,5 GB)
  --todos        os dois (padrão)

Uso:  python Code/llm/baixar_modelo.py [--resumo | --sentimento | --todos]
Requer: pip install -r requirements-llm.txt
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from esg_core.ia.config import carregar_config_ia  # noqa: E402
from esg_core.ia.local import baixar_modelo_resumo  # noqa: E402
from esg_core.llm.config import carregar_config  # noqa: E402
from esg_core.llm.download import baixar_modelo  # noqa: E402


def baixar(rotulo: str, funcao, cfg, nome: str, tamanho: str) -> bool:
    print(f"[{rotulo}] Baixando '{nome}' para {getattr(cfg, 'local_pasta_cache', getattr(cfg, 'pasta_cache', ''))} (tamanho aproximado: {tamanho})...")
    try:
        info = funcao(cfg)
    except ImportError as exc:
        print(f"  Dependências ausentes ({exc}). Instale: pip install -r requirements-llm.txt")
        return False
    except Exception as exc:  # noqa: BLE001
        print(f"  Falha no download: {type(exc).__name__}: {exc}\n  Confira a conexão e o espaço em disco.")
        return False
    print(f"  OK: {info['tamanho_mb']} MB no cache ({info['tempo_s']} s).")
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--resumo", action="store_true")
    g.add_argument("--sentimento", action="store_true")
    g.add_argument("--todos", action="store_true")
    a = ap.parse_args()
    fazer_resumo = a.resumo or a.todos or not (a.resumo or a.sentimento)
    fazer_sentimento = a.sentimento or a.todos or not (a.resumo or a.sentimento)
    ok = True
    if fazer_resumo:
        c = carregar_config_ia()
        ok &= baixar("resumo", baixar_modelo_resumo, c, c.local_modelo, "1 GB")
    if fazer_sentimento:
        c = carregar_config()
        ok &= baixar("sentimento", baixar_modelo, c, c.modelo_id, "0,5 GB")
    if ok:
        print("\nPróximo passo: python Code/llm/verificar_ia_local.py")
    sys.exit(0 if ok else 1)
