# Changelog

## Documentação — resultados da primeira execução real (11/12/2026)
**Adicionado**
- `Docs/Project/Evidencias_IA.md`: saídas **reais** da IA local (Qwen2.5-0.5B-Instruct, CPU) geradas pelo usuário, com análise (o que funcionou, o que falhou, causas prováveis e próximos passos).
- `Docs/Data_Report/Coleta_Real_Noticias.md`: coleta real de 40 manchetes (12/11/2026), com verificações de qualidade, achados e linha de base extrativa.
- ADR-032 e lições 14–17; Prompt_Engineering seção 9; LLM_Model_Selection seção 10.8.
**Alterado (documentação)**
- Model_Report, Exit_Report, LLM_Readiness, README, Project Charter, Data Summary Report e Apresentação: o status "não executado com o modelo real" foi substituído pelos resultados observados (pipeline ok; resumos e insights do 0,5 B abaixo do aceitável; respostas numéricas corretas; timeout em texto de ~10 mil caracteres); apresentação, itens 4.1 e 4.5 reescritos com os dados e as saídas reais.
**Não alterado (pendente):** nenhum código foi modificado. As melhorias sugeridas (prompt sem exemplo, confiança calculada, limiar no BM25, verificação sem falso positivo, instrumentação das evidências, correção do coletor) estão listadas em `Evidencias_IA.md` (seção 4).

## Etapa 6 — Troca da IA online por IA local
**Adicionado**
- **IA local (padrão):** provedor `local` com o modelo `Qwen/Qwen2.5-0.5B-Instruct` (Transformers + PyTorch, CPU, offline, sem chave): `Code/esg_core/ia/local.py` (`MotorHF`, `MotorLocal`, `ClienteLocal`).
- **Formato por seções** + leitor tolerante (`Code/esg_core/ia/secoes.py`) e **perfil de prompt para modelos pequenos**; capacidade em lotes de 6.000 caracteres, *map-reduce* e seleção extrativa para textos grandes.
- API: `POST /ia/local/carregar`; `/ia/status` com `pronto`/`local`; provedor `local` nas rotas de IA (API 1.2.0 → 1.3.0; 22 operações).
- Dashboard: seletor da IA local (estado, carregar, aviso de tempo), **alternativa extrativa sem IA** quando o modelo falta, avisos do modelo.
- Scripts: `Code/llm/verificar_ia_local.py` (diagnóstico com **texto real do projeto**), `baixar_modelo.py --resumo|--sentimento|--todos`.
- Documentos: `LLM_Model_Selection.md` (seção 10), `Prompt_Engineering.md` (5.1), ADR-026 a 031; Project Charter e Data Summary Report v6; Apresentação atualizada.
- Testes: 36 novos (`test_ia_local.py`, `test_ia_secoes.py`, `test_ia_local_fluxo.py`) — o fluxo roda sobre os textos reais coletados.
**Alterado**
- ⚠️ O **padrão** de `ESG_IA_PROVIDER` passou de `openai` para `local`. Provedores online continuam disponíveis e opcionais (`OPENAI_API_KEY`/`ANTHROPIC_API_KEY`); um pedido explícito de provedor online sem chave devolve erro (não há troca automática).
- O teto de chamadas por hora vale só para provedores online. Prompts: o título é omitido quando repete o texto (manchetes). `verificar_api_online.py` e `gerar_evidencias_ia.py` ajustados.
**Corrigido**
- Seleção extrativa deixava de "encher" a sobra do orçamento com frases pouco relevantes.

## Etapa 5 — IA online, sumarização e dashboard final
**Adicionado**
- `Code/esg_core/ia/`: clientes OpenAI e Anthropic (HTTP, retentativas, adaptação de parâmetros, redação de chaves), **prompts versionados**, sumarização com **map-reduce**, perguntas e respostas (BM25 + abstenção),
  insights de emissões, **verificação de fidelidade** (números e citações), cache, limite de custo e auditoria.
- API: `POST /sumarizar`, `/sumarizar/corpus`, `/perguntar`, `/insights/emissoes`, `GET /ia/status`, `/ia/historico`, `/previsao/emissoes`, `/qualidade` (21 operações no total; API 1.2.0).
- Previsão de emissões (3 métodos, backtest) e relatório de qualidade de dados (`esg_core/previsao.py`, `qualidade.py`).
- Dashboard: **Ciclo de dados**, **Resumos com IA** (corpus, texto, PDF, comparação de prompts), **Pergunte aos dados**, **Insights e previsão**; Visão geral reescrita.
- Scripts: `verificar_api_online.py`, `gerar_evidencias_ia.py`, `gerar_relatorio_qualidade.py`.
- Documentos: Prompt_Engineering, Model_Report, Data_Quality_Report, Exit_Report, ADR-016 a 025; Project Charter e Data Summary Report v5; Apresentação da solução final (Word).
- 68 testes novos (todos executáveis sem rede, chave ou FastAPI, exceto 8 de API).
**Alterado**
- Dashboard organizado pelo ciclo de dados (4 seções, 11 páginas); API 1.1.0 → 1.2.0; `/health` informa IA online; `.env` é lido pela API.
**Removido**
- Página "Preparação dos dados para LLM" (absorvida pelo Ciclo de dados).

## Etapa 4 — LLM local, API robusta, dashboard consumindo a API
**Adicionado**
- `Code/esg_core/llm/` — serviço de sentimento com modelo Hugging Face local (carga preguiçosa, offline por padrão, timeout, fila limitada, validação da saída).
- API: `POST /processar_texto`, `POST /processar_texto/lote`, `GET /modelo/status`, `POST /modelo/carregar`; Response Models em `App/api/schemas_llm.py`.
- Tratamento de erros padronizado (`App/api/erros.py`): envelope `{codigo, mensagem, detalhes, sugestao, request_id}`, `X-Request-ID`, `Retry-After`.
- Dashboard: página **Análise de texto (LLM local)**; **Dados e gráficos** agora consome `GET /emissoes` (com fallback local); `api_client.py`.
- Scripts `Code/llm/` (baixar, verificar, avaliar), `Scripts/remover_legados.py`, `requirements-llm.txt`, `Models/`.
- Documentos: `LLM_Model_Selection.md`, ADR-009 a 015; Project Charter e Data Summary Report v4.
- Testes: 41 novos (27 executáveis sem FastAPI; 14 de API pulados sem FastAPI).
**Alterado**
- ⚠️ Formato de erro de **todas** as rotas: `detail` → envelope padrão (`mensagem`, `detalhes`...).
- API 1.0.0 → 1.1.0; `/health` inclui estado do LLM; página *Preparação* reflete o sentimento implementado.
**Removido**
- `App/dashboard/README_app.md` e `Code/genai_reporting/` (resíduos de versões anteriores; `Code/llm` substitui). Use `Scripts/remover_legados.py` na sua pasta.

## Etapa 3 — Multipágina, API e preparação para LLM
Dashboard multipágina; FastAPI (consulta/envio); scraping aprimorado (BeautifulSoup); corpus JSONL e contexto de relatório; testes; documentos v3.

## Etapa 2 — Interatividade e scraping
Abas, cache, session_state, scraping com BeautifulSoup, nuvem de palavras, upload/download; documentos v2.

## Etapa 1 — Proposta e planejamento
Problemas ESG/ODS, Project Charter v1, Data Summary Report v1, estrutura TDSP, demo Streamlit.
