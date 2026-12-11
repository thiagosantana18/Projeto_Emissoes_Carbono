"""
Diagnóstico ponta a ponta da IA LOCAL de resumos: dependências, modelo no cache, carga, memória, velocidade e um resumo de verdade
sobre TEXTO REAL do projeto (manchetes e ODS coletados). Sai com código 1 se algo falhar. Rode depois de baixar o modelo
(`python Code/llm/baixar_modelo.py --resumo`) e sempre que a API devolver MODELO_INDISPONIVEL.

Uso:  python Code/llm/verificar_ia_local.py            # carga + 1 resumo
      python Code/llm/verificar_ia_local.py --completo # + 1 pergunta + insights sobre as emissões
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from esg_core import data_access as da  # noqa: E402
from esg_core.env import carregar_dotenv  # noqa: E402
from esg_core.ia import local as L  # noqa: E402
from esg_core.ia.config import carregar_config_ia  # noqa: E402
from esg_core.ia.servico import ServicoIA  # noqa: E402
from esg_core.llm.errors import ErroLLM  # noqa: E402

TEXTO_RESERVA = ("A empresa informa que reduziu em 12% as emissões de escopo 1 em 2025, principalmente com a renovação da frota de entregas. "
                 "O consumo de energia elétrica cresceu 4% por causa de uma nova unidade, mas 60% da energia contratada já vem de fontes renováveis. "
                 "A meta é neutralizar as emissões até 2035. O relatório não informa o custo das ações nem os resultados do escopo 3.")


def rss_mb():
    try:
        import psutil
        return psutil.Process(os.getpid()).memory_info().rss / 1024 ** 2
    except ImportError:
        return None


def texto_real() -> str:
    ods = da.carregar_ods()
    noticias = da.carregar_noticias(preencher_data=False)
    partes = [*ods["trecho"].dropna().astype(str).tolist(), *noticias["titulo"].dropna().astype(str).tolist()]
    return ". ".join(p.rstrip(".") for p in partes) + "." if partes else TEXTO_RESERVA


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--completo", action="store_true", help="também testa perguntas e insights")
    a = ap.parse_args()
    carregar_dotenv()
    cfg = carregar_config_ia()
    print(f"Modelo: {cfg.local_modelo}\nCache:  {cfg.local_pasta_cache} (offline={cfg.local_offline}, dispositivo={cfg.local_dispositivo}, dtype={cfg.local_dtype}, threads={cfg.local_threads})")
    print(f"Dependências (torch + transformers): {'OK' if L.dependencias_instaladas() else 'AUSENTES  →  pip install -r requirements-llm.txt'}")
    print(f"Arquivos do modelo no cache: {'sim' if L.cache_presente(cfg) else 'não  →  python Code/llm/baixar_modelo.py --resumo'}")
    servico = ServicoIA(cfg)
    antes = rss_mb()
    try:
        t0 = time.perf_counter()
        servico.aquecer_local()
        print(f"Carga do modelo: {time.perf_counter() - t0:.1f} s")
        depois = rss_mb()
        if antes and depois:
            print(f"Memória do processo: {antes:.0f} MB → {depois:.0f} MB (+{depois - antes:.0f} MB)")
        texto = texto_real()
        print(f"\n--- Resumo de um texto real do projeto ({len(texto)} caracteres) ---")
        t0 = time.perf_counter()
        r = servico.sumarizar_texto(texto, provedor="local", usar_cache=False)
        dt = time.perf_counter() - t0
        for aviso in r["avisos"]:
            print(f"[aviso] {aviso}")
        print(r["resumo"]["resumo_executivo"])
        for p in r["resumo"]["pontos_chave"][:4]:
            print(f"  • {p}")
        tok = r["tokens_saida"] or 0
        print(f"\nTempo: {dt:.1f} s | {r['n_chamadas']} chamada(s) ({r['metodo']}) | tokens gerados: {tok} (~{tok / dt:.1f}/s) | prompt: {r['versao_prompt']}")
        print(f"Fidelidade: {'✔ números e citações conferem' if r['fidelidade']['ok'] else '⚠ REVISAR: ' + str(r['fidelidade']['numeros_nao_encontrados'] + r['fidelidade']['citacoes_invalidas'])}")
        if a.completo:
            q = servico.perguntar("O que diz a meta 13.2 sobre integrar medidas da mudança do clima ao planejamento?", provedor="local", usar_cache=False)
            print(f"\n--- Pergunta ---\n{q['resposta']}\n(confiança {q['confianca']}; fontes {q['fontes_citadas']}; fidelidade {'ok' if (q['fidelidade'] or {}).get('ok', True) else 'REVISAR'})")
            i = servico.insights_emissoes(provedor="local", usar_cache=False)
            print("\n--- Insights ---")
            for d in i["insights"]["destaques"][:3]:
                print(f"  • {d['titulo']}: {d['detalhe']}")
            print(f"(fidelidade {'ok' if i['fidelidade']['ok'] else 'REVISAR'})")
    except ErroLLM as exc:
        print(f"\n[FALHA] {exc.codigo}: {exc.mensagem}")
        if exc.sugestao:
            print(f"Sugestão: {exc.sugestao}")
        return 1
    print("\nTudo certo: a IA local está funcionando.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
