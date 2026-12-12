# Monitoramento e Previsão de Emissões de Carbono Corporativas (ESG · ODS 12 e 13)

Projeto de ciência de dados com IA aplicada ao pilar **Ambiental (E)** do ESG, organizado com **CRISP-DM** (ciclo analítico) e **TDSP** (estrutura e documentação).
Ajuda pequenas e médias empresas a enxergar a pegada de carbono **e a transformar o volume de informação ESG em decisões**.

**Versão atual:** ciclo completo — coleta → qualidade → integração → modelagem → insights → apresentação — com **IA LOCAL**: resumos, perguntas e recomendações gerados por um modelo pequeno
(**Qwen2.5-0.5B-Instruct**) que roda **no seu computador**, em CPU, offline, **sem chave e sem enviar texto para fora**; sentimento com outro modelo local (DistilBERT); previsão de emissões; dashboard de 11 páginas e API REST de 22 operações.
LLMs online (OpenAI/Anthropic) continuam disponíveis, **opcionais**, para quem quiser mais qualidade.

## Arquitetura
```
Fontes ───────────► Code/ (pipeline) ──► Data/ ───► Code/esg_core ──► App/api (FastAPI) ◄── App/dashboard (Streamlit)
sites (BeautifulSoup)  data_acquisition/    raw/      dados, validação,   /emissoes  /noticias  /corpus  /previsao  /qualidade
gerador sintético      data_preparation/    processed/ corpus, previsão,    /processar_texto  → DistilBERT local (sentimento)
POST /emissoes, uploads                     Models/    qualidade, IA ───►  /sumarizar  /perguntar  /insights → IA LOCAL (Qwen2.5-0.5B)  | online opcional
                                           (cache HF)                      prompts versionados · leitor de seções · fidelidade · cache · auditoria
```
Toda saída de IA traz fontes, versão do prompt, tokens e uma **verificação automática de fidelidade** (números e citações conferidos contra as fontes).

## Como executar
Requer Python 3.10+. A partir da **raiz do projeto**:
```bash
python -m venv venv
venv\Scripts\activate            # Windows   (Linux/macOS: source venv/bin/activate)
pip install -r requirements.txt

uvicorn App.api.main:app --reload           # API        → http://127.0.0.1:8000/docs   (um terminal)
streamlit run App/dashboard/app.py          # dashboard  → http://localhost:8501        (outro terminal)
```
Dados de exemplo acompanham o projeto: painel, gráficos, previsão e qualidade funcionam logo após a instalação. O dashboard usa a API quando ela está no ar e, se não estiver, cai para os arquivos locais (com aviso).

### IA local de resumos, perguntas e insights — preparação (uma vez)
```bash
pip install -r requirements-llm.txt                  # torch + transformers (CPU)
python Code/llm/baixar_modelo.py --resumo            # ~1 GB, com internet; depois tudo roda offline
python Code/llm/verificar_ia_local.py --completo     # carga, memória, velocidade e um resumo de TEXTO REAL do projeto
python Scripts/gerar_evidencias_ia.py --comparar-prompts    # saídas reais → Docs/Project/Evidencias_IA.md
```
Sem isso o sistema segue funcionando: as rotas de IA respondem **503** com a instrução do que falta e a página *Resumos com IA* mostra um **resumo extrativo** (sem modelo) como alternativa.
**Hardware:** ~4 GB de RAM livres e sem GPU bastam (estimativa; `ESG_LOCAL_DTYPE=bfloat16` usa metade da memória). **Velocidade:** em CPU, de dezenas de segundos a alguns minutos por resumo.
**Qualidade (observada em execução real, 11/12/2026):** o modelo de 0,5 B acerta **perguntas numéricas** ancoradas nos dados, mas **resume e gera insights mal** (copiou o exemplo do prompt, generalizou, inventou) — trate esses resultados como **rascunho** e revise sempre. Para mais qualidade use `ESG_LOCAL_MODEL=Qwen/Qwen2.5-1.5B-Instruct` ou um provedor online. Texto grande pode estourar o limite: `ESG_LOCAL_TIMEOUT=600`. Detalhes: `Docs/Project/Evidencias_IA.md` e `Docs/Project/LLM_Model_Selection.md` (seção 10).

### IA online (OPCIONAL) — se você preferir OpenAI ou Anthropic
```bash
copy .env.example .env                          # defina OPENAI_API_KEY ou ANTHROPIC_API_KEY e, se quiser, ESG_IA_PROVIDER=openai
python Code/llm/verificar_api_online.py         # 1 chamada mínima: chave, modelo e JSON
```
Com provedor online os textos são enviados ao provedor (não envie dados pessoais ou confidenciais); há cache e teto de chamadas por hora.

### Sentimento com modelo local (opcional)
```bash
python Code/llm/baixar_modelo.py --sentimento && python Code/llm/verificar_modelo.py
```

### Atualizar dados e documentos gerados
```bash
python Scripts/atualizar_dados.py                  # scraping (ODS + notícias, com robots.txt) → corpus
python Scripts/gerar_relatorio_qualidade.py        # Docs/Data_Report/Data_Quality_Report.md
python Scripts/remover_legados.py                  # lista resíduos de versões antigas (--executar remove)
```
Se você já tem seus `Data/raw/noticias_esg.csv` e `ods_conteudo.csv` reais, **mantenha-os**.

## O que há no dashboard (menu lateral)
| Seção | Página | O que responde |
|---|---|---|
| Projeto | Visão geral · **Ciclo de dados** | o problema e a solução · cada etapa do ciclo com números reais |
| Dados e análises | Dados e gráficos · Notícias e nuvem de palavras · Estatísticas e qualidade | quanto emitimos, o que se fala, os dados são confiáveis? |
| **IA e insights** | **Resumos com IA** | resume notícias/ODS coletados ou **um relatório em PDF** (IA local); compara prompts v1 × v2; alternativa sem IA |
| | **Pergunte aos dados** | perguntas em linguagem natural, com fontes (e "não sei" quando não há base) |
| | **Insights e previsão** | previsão com backtest + destaques, riscos e recomendações ligadas aos ODS |
| | Análise de texto (LLM local) | sentimento de um texto ou das manchetes |
| Serviços | Upload e download · API (FastAPI) | enviar dados · testar a API |

## API (22 operações — detalhes e envelope de erros em `Docs/API/API_Documentation.md`)
| Grupo | Rotas |
|---|---|
| Emissões | `GET/POST /emissoes` · `POST /emissoes/lote` · `GET /emissoes/resumo` |
| Textos coletados | `GET /noticias` · `/ods` · `/corpus` · `/corpus/contexto-relatorio` |
| Sentimento (local) | `POST /processar_texto` (+ `/lote`) · `GET /modelo/status` · `POST /modelo/carregar` |
| **IA (local por padrão)** | **`POST /sumarizar`** · `/sumarizar/corpus` · `/perguntar` · `/insights/emissoes` · `GET /ia/status` · `/ia/historico` · `POST /ia/local/carregar` |
| Análises | `GET /previsao/emissoes` · `/qualidade` · `/health` |

Erros: sempre `{codigo, mensagem, detalhes, sugestao, request_id}` (422, 404, 429, 502, 503, 504…).

## Estrutura de pastas (TDSP)
```
App/api/ · App/dashboard/       API FastAPI · dashboard Streamlit (views/, ui_ia.py, api_client.py)
Code/esg_core/                  dados, validação, corpus, previsão, qualidade, llm/ (sentimento), ia/ (IA: local.py, provedores online, prompts, secoes.py, sumarização, QA, insights, fidelidade)
Code/data_acquisition/ · data_preparation/ · llm/        scrapers e gerador · corpus · scripts dos modelos locais
Data/raw|processed|interim|external/      Models/ (cache dos modelos locais, não versionado)
Docs/Project|Data_Report|Model_Report|API|Presentations/     Scripts/     tests/
```

## Testes
```bash
python -m unittest discover -s tests -v      # ou: pytest
pip install -r requirements-dev.txt           # inclui FastAPI + httpx: habilita os testes de API (29 pulados sem isso)
```
**175 testes** (146 executam sem FastAPI). Os testes usam **dublês** (modelo, HTTP e módulos `torch`/`transformers` simulados) e o fluxo da IA local roda sobre os **textos reais coletados**: nenhum modelo real foi executado no desenvolvimento (a primeira execução real foi feita pelo usuário em 11/12/2026: `Docs/Project/Evidencias_IA.md`).
A validação real é feita por `verificar_ia_local.py` (IA local), `verificar_modelo.py` (sentimento) e, se usar online, `verificar_api_online.py`.

## Documentação (TDSP)
`Docs/Project/Project_Charter.docx` (v6) · `Docs/Data_Report/Data_Summary_Report.docx` (v6) · `Data_Quality_Report.md` · `Docs/Model_Report/Model_Report.md` · `Docs/Project/Exit_Report.md` ·
`Prompt_Engineering.md` · `LLM_Model_Selection.md` · `Decision_Log.md` (ADR-001 a 031) · `Docs/API/API_Documentation.md` · `Docs/Presentations/Apresentacao_Solucao_Final.docx` · `CHANGELOG.md`

## Status
- [x] Ciclo completo · **IA local (Qwen2.5-0.5B-Instruct) integrada à API e ao dashboard** · previsão com backtest · sentimento local · LLM online opcional
- [x] **Primeira execução real feita (11/12/2026):** `Docs/Project/Evidencias_IA.md` · coleta real de 40 manchetes: `Docs/Data_Report/Coleta_Real_Noticias.md`
- [ ] **Melhorar a qualidade da IA local** (prompt sem exemplo fictício, modelo 1,5 B, confiança calculada, limiar no BM25), **registrar tempos e memória** e preencher a avaliação humana
- [ ] **Corrigir o coletor de notícias:** data de publicação ausente em 100% das manchetes e rótulo "ESG" colado a 4 títulos
- [ ] **Medir o sentimento**: rotular o gabarito (≥ 50 manchetes reais) · rodar com **dados reais** da empresa · integrar a Climatiq API

## Avisos
- Dados de atividade/emissão **sintéticos** (demonstração); textos de notícias e ODS são **reais** (scraping). Fatores de emissão: valores de referência fixos.
- Resumos e respostas de IA devem ser **revisados por uma pessoa** antes de apoiar decisões; o modelo local é pequeno e pode errar mais que um LLM grande.
- API **sem autenticação**: uso local.
