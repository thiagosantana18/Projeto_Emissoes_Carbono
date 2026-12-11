# Code/llm — scripts dos modelos locais (e da IA online opcional)

| Script | Função |
|---|---|
| `baixar_modelo.py [--resumo\|--sentimento\|--todos]` | baixa os modelos para `Models/hf_cache` (uma vez, com internet): IA de resumos (~1 GB) e/ou sentimento (~0,5 GB) |
| **`verificar_ia_local.py [--completo]`** | diagnóstico da **IA local de resumos**: dependências, cache, carga, memória, velocidade e um resumo de **texto real do projeto** (+ pergunta e insights com `--completo`); código de saída 1 se falhar |
| `verificar_modelo.py` | diagnóstico do modelo de **sentimento** (carga, memória, latência, 3 frases) |
| `avaliar_sentimento.py prever\|avaliar` | sentimento das notícias do corpus / comparação com o gabarito humano |
| `verificar_api_online.py` | (**opcional**) uma chamada mínima ao provedor online configurado (OpenAI/Anthropic) |

A lógica está em `Code/esg_core/ia/` (IA: `local.py`, provedores online, prompts, `secoes.py`, sumarização, QA, insights, fidelidade) e `Code/esg_core/llm/` (sentimento).
Escolha dos modelos: `Docs/Project/LLM_Model_Selection.md`. Pré-requisito: `pip install -r requirements-llm.txt`.
Evidências com saídas reais: `python Scripts/gerar_evidencias_ia.py --comparar-prompts` (IA local por padrão).
