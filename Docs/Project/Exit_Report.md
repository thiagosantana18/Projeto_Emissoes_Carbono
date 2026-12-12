# Exit Report (TDSP) — encerramento do projeto

**Projeto:** Monitoramento e Previsão de Emissões de Carbono Corporativas com IA · **Pilar ESG:** Ambiental · **ODS:** 12 e 13 · **Metodologia:** CRISP-DM + TDSP

## 1. O que foi entregue
Uma aplicação que percorre o ciclo completo de ciência de dados: **coleta** (scraping com robots.txt, API, uploads) → **limpeza e qualidade** (validação, relatório) → **integração** (camada única `esg_core`)
→ **modelagem** (previsão estatística, sentimento local e **IA local de resumos**) → **insights** (resumos, perguntas, recomendações com fidelidade verificada) → **apresentação** (dashboard de 11 páginas, API REST de 22 operações, documentos).
**A IA roda no computador do usuário** (Qwen2.5-0.5B-Instruct, CPU, offline, sem chave e sem enviar texto para fora); LLMs online (OpenAI/Anthropic) são opcionais.
Código: 74 arquivos Python; **175 testes automatizados** (146 executados e aprovados no ambiente de desenvolvimento; 29 de API pulados por falta do FastAPI nesse ambiente).

## 2. Objetivos do Project Charter × resultado
| Objetivo / critério | Resultado | Evidência e ressalva |
|---|---|---|
| Atualizar dados mensal/trimestralmente | ✅ Atingido | scraping agendável (`Scripts/atualizar_dados.py`), upload de CSV, `POST /emissoes` |
| Previsão com MAPE < 15% | ✅ Atingido **na amostra sintética** | MAPE 3,53% (backtest) — `Model_Report.md`. Não prova desempenho em dados reais |
| Identificar as principais fontes de emissão | ✅ Atingido (análise descritiva) | Diesel (frota) 57,6%; Gás natural (caldeira) 25,2%; Eletricidade (rede) 11,6%. É análise de concentração (Pareto), não *feature importance* de um modelo de ML |
| Conformidade da coleta (robots.txt) | ✅ Implementado | verificação antes de cada coleta; lógica testada com robots.txt de exemplo |
| API documentada, com validação de entrada | ✅ Atingido | 22 operações, OpenAPI, envelope de erro único; testes de API escritos (executar com FastAPI instalado) |
| Rastreabilidade dos dados para IA | ✅ Atingido | `doc_id`, fonte e URL em todo documento; data de coleta nunca vira data de publicação |
| Qualidade dos dados | 🟡 Parcial | Coleta real (40 manchetes): URLs ✅ (achado da amostra resolvido); **100% sem data de publicação**; 4 títulos com o rótulo "ESG" colado — `Docs/Data_Report/Coleta_Real_Noticias.md`. Regenerar o relatório completo com `gerar_relatorio_qualidade.py` |
| **IA local, simples, que roda em qualquer hardware** | 🟡 **Executada na máquina do usuário (11/12/2026)** | Rodou em CPU/offline, mas **sem tempos nem memória registrados**; um texto de ~10 mil caracteres excedeu o limite de 240 s (ajustar `ESG_LOCAL_TIMEOUT`). Medir com `verificar_ia_local.py` |
| **Sumarização automática com LLM** | 🟡 Executada; **qualidade insuficiente** em resumos e insights | 1 execução real (`Evidencias_IA.md`): o modelo copiou o exemplo do prompt, generalizou e inventou; bom em perguntas numéricas. Resumos e insights = rascunho a revisar |
| Qualidade do relatório por IA (sem números divergentes) | 🟡 Medido em 1 execução | a verificação pegou 1 número inventado, mas deu falso positivo (numeração de lista) e **não detecta invenção textual**; "fidelidade ✅" ≠ correto |
| Qualidade do sentimento em manchetes | ⏳ Pendente | exige rotular o gabarito (≥ 50 manchetes reais) |
| Reduzir ≥ 80% do tempo de elaboração do relatório ESG | ⏳ **Não medido** | sem cronometragem com usuários; em CPU a IA local leva de dezenas de segundos a minutos por resumo (estimativa) |
| Dashboard simples e profundo | ✅ Entregue | 11 páginas em 4 seções; erros com ação sugerida; alternativa sem IA quando o modelo falta. Sem teste de usabilidade com usuários |

Legenda: ✅ atingido · 🟡 parcial · ⏳ pendente.

## 3. Entregáveis TDSP
| Artefato | Local | Versão |
|---|---|---|
| Project Charter | `Docs/Project/Project_Charter.docx` | v6 |
| Data Summary Report (dicionário de dados e integração) | `Docs/Data_Report/Data_Summary_Report.docx` | v6 |
| Data Quality Report | `Docs/Data_Report/Data_Quality_Report.md` | gerado por script |
| Model Report | `Docs/Model_Report/Model_Report.md` | final |
| Engenharia de prompts (inclui o perfil para modelos pequenos) | `Docs/Project/Prompt_Engineering.md` | final |
| Escolha dos modelos locais (sentimento e resumos) | `Docs/Project/LLM_Model_Selection.md` | final |
| Registro de decisões (ADR-001 a 031) e lições | `Docs/Project/Decision_Log.md` | final |
| Documentação da API | `Docs/API/API_Documentation.md` | final |
| Apresentação da solução | `Docs/Presentations/Apresentacao_Solucao_Final.docx` | atualizada (IA local) |
| Evidências da IA (execução real + análise) | `Docs/Project/Evidencias_IA.md` | gerado em 11/12/2026 |
| Coleta real de notícias | `Docs/Data_Report/Coleta_Real_Noticias.md` | novo |
| Exit Report | este documento | final |

## 4. Como o cliente pode aceitar a solução em ~20 minutos (checklist)
1. `pip install -r requirements.txt` · `streamlit run App/dashboard/app.py` → **Visão geral** e **Ciclo de dados** (todas as etapas com números).
2. Em *Dados e gráficos*, filtrar por unidade/atividade; em *Estatísticas e qualidade*, ver o checklist.
3. `uvicorn App.api.main:app --reload` → `http://127.0.0.1:8000/docs`: testar `GET /emissoes` e `POST /emissoes` (o registro novo aparece no dashboard).
4. **IA local:** `pip install -r requirements-llm.txt` · `python Code/llm/baixar_modelo.py --resumo` (uma vez, ~1 GB) · `python Code/llm/verificar_ia_local.py --completo` → deve terminar com "Tudo certo" e mostrar carga, memória, velocidade e um resumo de texto real.
5. Em *Resumos com IA*: resumir as notícias coletadas e enviar um relatório em PDF; conferir **fidelidade**, **fontes** e os avisos (a IA local pode responder fora do formato; o sistema avisa).
6. Em *Pergunte aos dados*: uma pergunta com resposta nos dados e uma sem (a IA deve dizer que não sabe e o modelo nem é chamado).
7. `python Scripts/gerar_evidencias_ia.py --comparar-prompts` → `Docs/Project/Evidencias_IA.md` com as saídas reais.
8. (Opcional) `python Code/llm/baixar_modelo.py --sentimento` → página *Análise de texto (LLM local)*; ou uma chave de OpenAI/Anthropic no `.env` para usar IA online.

## 5. Limitações e riscos que permanecem
- **Dados de emissão sintéticos** e fatores de emissão de referência (sem consulta real à Climatiq API). Conclusões numéricas são ilustrativas.
- **A IA local foi executada de verdade uma vez (11/12/2026)** pelo usuário; o ambiente de desenvolvimento nunca rodou o modelo. Resultado: pipeline ok, **qualidade insuficiente em resumos e insights** e um timeout em texto de ~10 mil caracteres (`Evidencias_IA.md`). Velocidade e memória ainda não medidas.
- **Qualidade do modelo pequeno (confirmada):** o modelo de 0,5 B copiou o exemplo do prompt, generalizou e inventou atribuições, e declarou confiança "alta" numa resposta irrelevante. A verificação cobre números e citações, **não** afirmações qualitativas: **revisão humana obrigatória**; usar com confiança só respostas numéricas ancoradas.
- **Velocidade:** em CPU, dezenas de segundos a minutos por geração; relatórios longos usam lotes e seleção extrativa (perda de detalhe).
- API sem autenticação (uso local). Se um provedor online for usado, os textos saem do ambiente.
- Corpus pequeno e de fonte única; sentimento e resumos refletem esse recorte. Previsão com 24 meses (2 ciclos sazonais) e dados sintéticos.

## 6. Recomendações de continuidade
1. Aplicar as ações de `Evidencias_IA.md` (seção 4): prompt local **sem o exemplo fictício**; `ESG_LOCAL_MODEL=Qwen/Qwen2.5-1.5B-Instruct`; `ESG_LOCAL_TIMEOUT=600`; confiança calculada (não declarada); limiar de relevância no BM25; ignorar numeração de listas na verificação; registrar tempos. Repetir `gerar_evidencias_ia.py --comparar-prompts` e a avaliação humana.
1b. Corrigir o coletor de notícias: ler a data de publicação e remover o rótulo "ESG" colado ao título.
2. Rodar com **dados reais** da empresa (POST /emissoes / upload) e repetir backtest e qualidade.
3. Rotular o gabarito de sentimento (≥ 50) e medir; só então usar os resultados em decisões.
4. Integrar a Climatiq API (fatores com versão) e ampliar fontes de notícias.
5. Autenticação na API, banco de dados no lugar de CSV, *embeddings* para a busca quando o corpus crescer, variante quantizada (Ollama/llamafile) para hardware ainda mais limitado.

## 7. Lições aprendidas
1. **Schema drift entre scraper e app** derrubou o dashboard → loaders defensivos + teste de regressão.
2. **Duas versões do mesmo arquivo** geraram "dados não encontrados" → um só arquivo e raiz detectada automaticamente.
3. **Datas honestas:** preencher publicação com data de coleta enganaria citações → nulo no corpus.
4. **Extrair zip sobre projeto antigo não apaga o que foi removido** → `remover_legados.py`.
5. **Não afirmar o que não foi medido:** estimativas e medições são distinguidas em todos os documentos.
6. **LLM sem verificação é risco de conformidade:** a checagem automática de números/citações é tão importante quanto o prompt.
7. **Isolar dependências pesadas e opcionais** (torch, PDF, provedores) mantém o projeto utilizável por quem só quer o dashboard.
8. **Testar com dublês** (HTTP, LLM, pipeline, módulos) torna possível validar erros, timeouts e limites sem rede, modelo nem custo.
9. **Reaproveitar um modelo só vale se ele faz a tarefa:** o classificador de sentimento não gera texto.
10. **Modelo pequeno pede prompt e leitor de saída próprios** (seções tolerantes em vez de JSON estrito), e a degradação deve ser elegante (aviso e alternativa sem IA).
11. **Uma execução real vale mais que mil testes simulados:** ela revelou a cópia do exemplo do prompt, o falso positivo da verificação e o timeout — nada disso apareceu com o motor simulado.
12. **"Verificado" não é "correto":** o selo de fidelidade só cobre números e citações; é preciso dizer isso na interface e na documentação.
13. **Dados reais trazem problemas novos** (datas ausentes, rótulos colados, temas fora do assunto) que a amostra antiga escondia.
