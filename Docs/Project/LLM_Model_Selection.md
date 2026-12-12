# Escolha do modelo de linguagem local

**Decisão:** `lxyuan/distilbert-base-multilingual-cased-sentiments-student` (Hugging Face Hub), executado localmente com
`transformers` + `torch` em CPU, para **classificação de sentimento** (positivo / neutro / negativo) de textos em português.

> Pesquisa nos cartões dos modelos no Hugging Face Hub em nov/2026. Onde um número foi **estimado** (e não lido de um cartão
> ou medido), isso está dito. **Nada foi medido na máquina de desenvolvimento deste projeto** — os requisitos de hardware abaixo
> são estimativas; `python Code/llm/verificar_modelo.py` mede memória e latência reais na sua máquina.

## 1. Requisitos que guiaram a escolha
- Máquina **modesta** (sem GPU assumida) e projeto **protótipo** → "o mais simples possível".
- Rodar **localmente**, sem nuvem, com Transformers e PyTorch.
- Português do Brasil; dados disponíveis hoje: **manchetes** de notícias ESG (ver `LLM_Readiness.md`).

## 2. Por que a tarefa é sentimento (e não resumo ou geração)
| Tarefa | Dados que temos | Peso do modelo | Conclusão |
|---|---|---|---|
| **Sentimento** | 18+ manchetes (curtas), gabarito pronto para rotular | encoder pequeno (~0,1 B parâmetros) | ✅ viável agora, em CPU |
| Resumo | não há textos longos (só títulos e trechos ≤ 600 caracteres) | modelo seq2seq de ≥ 2 GB | ❌ falta dado e sobra peso |
| Perguntas e respostas / relatórios | corpus pequeno e contexto numérico | LLM generativo (≥ 0,5 B parâmetros, lento em CPU) | ⏭️ etapa futura |

## 3. Candidatos avaliados
| Modelo | Tarefa | Tamanho | Licença | Português | Observações (fonte: cartão do modelo, salvo indicação) |
|---|---|---|---|---|---|
| **lxyuan/distilbert-base-multilingual-cased-sentiments-student** | sentimento 3 classes | ≈135 M parâmetros (pesos em F32 ≈ **0,5 GB**, estimado: 135 M × 4 bytes) | Apache-2.0 | sim (12 idiomas) | Aluno destilado do `distilbert-base-multilingual-cased`, com professor `mDeBERTa-v3-base-mnli-xnli`; concordância aluno–professor de **88,29 %** reportada |
| cardiffnlp/twitter-xlm-roberta-base-sentiment | sentimento 3 classes | família XLM-R base ≈ 278 M parâmetros (≈ 1,1 GB em F32, estimado) | não verificada | sim (8 idiomas) | **Treinado em tweets** (domínio diferente de manchetes); ~2× maior |
| csebuetnlp/mT5_multilingual_XLSum | resumo abstrativo | arquivo de pesos de **2,33 GB** (2.329.707.353 bytes) | CC BY-NC-SA 4.0 (**não comercial**) | sim (ROUGE-1/2/L em pt: 37,17 / 15,90 / 28,56) | Pesado para a máquina; sem textos longos para usar |
| Qwen/Qwen2.5-0.5B-Instruct | geração geral (resumo, Q&A, relatórios) | ≈ 0,5 B parâmetros (≈ 1 GB em 16 bits, estimado) | Apache-2.0 | listado | Dados lidos de um espelho do cartão — confirme no cartão oficial. Geração em CPU é lenta; qualidade em português modesta (julgamento, não medido). **Candidato futuro** para relatórios |

## 4. Matriz de decisão
Pesos: desempenho 35 %, custo computacional local 35 %, acessibilidade local 30 %. Notas de 1 a 5 são **julgamento da equipe**
com base nos cartões, não um benchmark próprio.

| Modelo | Desempenho | Custo local | Acessibilidade | **Total** |
|---|---|---|---|---|
| **DistilBERT multilíngue (sentimento)** | 3 | 5 | 5 | **4,30** |
| XLM-R base (tweets) | 3 | 3 | 4 | 3,30 |
| Qwen2.5-0.5B-Instruct | 2 | 3 | 4 | 2,95 |
| mT5 XLSum | 4 (para resumo) | 1 | 3 | 2,65 |

## 5. Justificativa por critério
**Desempenho.** É um classificador de **3 classes (positive/neutral/negative) com português entre os idiomas de treino**, o que casa
exatamente com a tarefa e com o gabarito do projeto. Ressalva importante: o cartão reporta **concordância com o professor (88,29 %)**,
não acurácia contra rótulos humanos — o modelo foi destilado sem usar as anotações originais. Por isso a qualidade **para manchetes ESG
precisa ser medida**: rotule `Data/processed/avaliacao/sentimento_gold_template.csv` e rode `python Code/llm/avaliar_sentimento.py avaliar`.
Manchetes jornalísticas tendem a ser neutras; espere muitas previsões "neutro".

**Custo computacional local.** Menor entre os candidatos: encoder pequeno, sem geração token a token. Estimativas (a confirmar com
`verificar_modelo.py`): disco ≈ 0,5 GB do modelo + ≈ 0,2 GB do `torch` CPU no Windows; RAM do processo na faixa de **1 a 1,5 GB**;
CPU comum é suficiente (frases curtas na ordem de dezenas a poucas centenas de ms); **GPU não é necessária**.
Limites configuráveis protegem a máquina: 2000 caracteres/texto, 256 tokens, 1 inferência por vez, fila de 4, timeout de 30 s.

**Acessibilidade local.** Carrega com `AutoTokenizer` / `AutoModelForSequenceClassification` (Transformers), licença **Apache-2.0**
(uso livre), pesos em safetensors, download único e depois **100 % offline** (`local_files_only`). Troca de modelo por variável de
ambiente (`ESG_LLM_MODEL`), desde que use os rótulos positive/neutral/negative.

## 6. Como a integração local funciona
```
Dashboard (Streamlit) ──HTTP──► FastAPI: POST /processar_texto ──► ServicoSentimento ──► pipeline("text-classification")
   Análise de texto            validação (Pydantic) + erros         carga preguiçosa,        tokenizador + DistilBERT
                               padronizados (envelope)              thread única, timeout     lendo Models/hf_cache (offline)
```
Passo a passo (a partir da raiz do projeto):
```bash
pip install -r requirements.txt -r requirements-llm.txt
python Code/llm/baixar_modelo.py      # uma vez, com internet (~0,5 GB) → Models/hf_cache
python Code/llm/verificar_modelo.py   # carga, memória, latência e 3 frases de teste
uvicorn App.api.main:app --reload     # API;  Swagger em http://127.0.0.1:8000/docs
streamlit run App/dashboard/app.py    # página "Análise de texto (LLM local)"
```
Código: `Code/esg_core/llm/` (config, erros, serviço, métricas), rotas em `App/api/routers/llm.py`, modelos de resposta em `App/api/schemas_llm.py`.

## 7. Limitações e riscos
- Qualidade em manchetes ESG **não medida**; depende do gabarito humano (pendente).
- Português é 1 de 12 idiomas do modelo; ironia e jargão financeiro/ambiental podem errar.
- Textos > 256 tokens são truncados (a resposta informa `truncado`).
- Uma inferência por vez: adequado a protótipo, não a produção.
- Fixe `ESG_LLM_REVISION` (commit do Hub) para reprodutibilidade; sem isso, o cache reflete a versão baixada no dia.

## 8. Evolução
Gerar relatórios/Q&A → LLM generativo pequeno (ex.: Qwen2.5-0.5B-Instruct), avaliando latência em CPU; resumir → coletar textos longos
primeiro e reavaliar modelos (atenção a licença não comercial e ao tamanho do mT5 XLSum).

## 9. Fontes consultadas
- https://huggingface.co/lxyuan/distilbert-base-multilingual-cased-sentiments-student
- https://huggingface.co/csebuetnlp/mT5_multilingual_XLSum
- https://huggingface.co/cardiffnlp/twitter-xlm-roberta-base-sentiment-multilingual e https://arxiv.org/pdf/2104.12250v2.pdf (família XLM-R tweets)
- Cartões do Qwen2.5-0.5B-Instruct (espelhos consultados; confirmar no oficial)

## 10. Modelo local para sumarização, perguntas e insights (Etapa 6)
**Decisão:** `Qwen/Qwen2.5-0.5B-Instruct` (Hugging Face), executado localmente com `transformers` + `torch`, é o padrão da IA do projeto. Os LLMs online (OpenAI/Anthropic) continuam disponíveis, **opcionais**.

### 10.1 Por que o modelo de sentimento não serve para resumir
O `DistilBERT` da seção 1–9 é um **classificador** (*encoder*): recebe um texto e devolve um rótulo (positivo/neutro/negativo). Ele **não gera texto**, portanto não resume, não responde e não recomenda.
Sumarizar exige um modelo **generativo** (*decoder*/instrução). Por isso foi necessário escolher um novo modelo, seguindo os mesmos critérios: simples, leve, local, sem nuvem.

### 10.2 Requisitos
Rodar em **qualquer hardware** (CPU comum, poucos GB de RAM, sem GPU); carregar com Transformers/PyTorch; português do Brasil; sem cadastro/aceite de licença no Hub; licença permissiva; protótipo ("o mais simples possível").

### 10.3 Candidatos avaliados
| Modelo | Tipo | Tamanho | Português | Observações (cartão do modelo, salvo indicação) |
|---|---|---|---|---|
| **Qwen/Qwen2.5-0.5B-Instruct** | LLM generativo ajustado para instruções | **0,49 B** parâmetros (0,36 B sem *embeddings*); pesos em BF16 ≈ **1 GB** (estimado: 494 M × 2 bytes) | sim (suporta mais de 29 idiomas, incluindo português) | Contexto de 32.768 tokens; exige `transformers` ≥ 4.37; existem variantes quantizadas (GGUF/llamafile) para hardware ainda mais limitado; licença Apache-2.0 (conferir no cartão oficial) |
| Qwen/Qwen2.5-1.5B-Instruct | mesma família, maior | ≈ 1,5 B (estimado) | sim | Melhor qualidade, ≈ 3× a memória: **opção de *upgrade*** via `ESG_LOCAL_MODEL` |
| csebuetnlp/mT5_multilingual_XLSum | seq2seq para resumo | pesos de **2,33 GB** (2.329.707.353 bytes) | sim | Licença CC BY-NC-SA (**não comercial**); pesado demais para "qualquer hardware" |
| lxyuan/distilbert-…-sentiments-student | classificador | ≈ 135 M | sim | **Já implementado** (sentimento) — **não gera texto** |
| Modelos com aceite de licença no Hub (ex.: família Llama, Gemma) | generativos | variam | variam | Exigem login/aceite (*gated*): atrito incompatível com "qualquer usuário"; não avaliados em detalhe |

### 10.4 Matriz de decisão
Pesos: desempenho 35 %, custo computacional local 35 %, acessibilidade local 30 %. Notas de 1 a 5 são **julgamento da equipe** a partir dos cartões — não um benchmark próprio.
| Modelo | Desempenho | Custo local | Acessibilidade | **Total** |
|---|---|---|---|---|
| **Qwen2.5-0.5B-Instruct** | 2 | 5 | 5 | **3,95** |
| Qwen2.5-1.5B-Instruct | 3 | 3 | 4 | 3,30 |
| mT5 XLSum | 4 | 1 | 2 | 2,35 |

### 10.5 Justificativa
- **Acessibilidade:** sem cadastro, sem chave, sem nuvem; baixa uma vez (~1 GB) e depois funciona **offline**; os textos **não saem do computador** (privacidade, sem custo por uso).
- **Custo computacional (estimativas — meça com `python Code/llm/verificar_ia_local.py`):** RAM ≈ 2 GB em `float32` (≈ 1 GB em `bfloat16`) mais ~0,5–1 GB do PyTorch → **4 GB livres bastam**; disco ≈ 1 GB do modelo + ~0,2 GB do `torch` CPU (Windows); sem GPU. Em CPU de notebook, a geração fica na ordem de **5 a 20 tokens por segundo** (estimativa): uma resposta de ~300 tokens leva de ~15 s a ~1 min.
- **Desempenho (nota 2 de 5, honesta):** é um modelo **pequeno**. Entende português e segue instruções, mas erra mais que os LLMs grandes: pode omitir detalhes, repetir-se ou desobedecer ao formato. **A qualidade com este modelo ainda não foi medida.**
- **Mais leve ainda?** (1) `ESG_LOCAL_DTYPE=bfloat16` (metade da memória); (2) variante quantizada via Ollama/llamafile, acessada por `ESG_OPENAI_BASE_URL` (não testada aqui); (3) se nada disso couber, a página de resumos mostra o **resumo extrativo** (sem modelo) como alternativa.

### 10.6 Como a integração funciona
```
Dashboard ──HTTP──► API: POST /sumarizar ──► ServicoIA (cache · auditoria · fidelidade) ──► ClienteLocal ──► MotorLocal ──► MotorHF
 Resumos com IA      (provedor "local")       prompts COMPACTOS + formato por SEÇÕES          fila limitada · timeout   carga preguiçosa, offline,
                                              leitor tolerante · map-reduce · seleção extrativa                          Models/hf_cache, 1 geração por vez
```
```bash
pip install -r requirements.txt -r requirements-llm.txt
python Code/llm/baixar_modelo.py --resumo        # uma vez, com internet (~1 GB)
python Code/llm/verificar_ia_local.py --completo  # carga, memória, velocidade e um resumo de TEXTO REAL do projeto
uvicorn App.api.main:app --reload                 # a IA local é o padrão (ESG_IA_PROVIDER=local)
```
### 10.7 Adaptações porque o modelo é pequeno
Formato por **seções** (e não JSON), prompts mais curtos, lotes de **6.000 caracteres** (acima disso, *map-reduce*; acima da capacidade total, seleção extrativa das frases mais representativas), decodificação **gulosa** (mesmo texto → mesmo resumo), limite de contexto e de tempo.
Detalhes em `Prompt_Engineering.md` (seção 5.1) e `Decision_Log.md` (ADR-026 a 031).

### 10.8 Observações da primeira execução real (11/12/2026)
O modelo **rodou na máquina do usuário** (CPU, offline), o que confirma o critério "simples e local". A qualidade, porém, **ficou abaixo do esperado** em resumos e insights: copiou o exemplo do prompt, generalizou, inventou atribuições e declarou confiança "alta" numa resposta irrelevante; foi **bom** em respostas numéricas ancoradas em contexto estruturado (ex.: "diesel 57,6% = 394.940,64 kgCO2e"). Um texto de ~10 mil caracteres excedeu 240 s numa geração.
A nota de **desempenho 2 de 5** da matriz (10.4) é mantida para respostas numéricas e **seria menor (1) para resumo e insights** — a matriz é julgamento, e a execução real confirmou o lado pessimista. Decisão: manter o 0,5 B como padrão "que roda em qualquer lugar", tratar resumos/insights como **rascunho** e **testar o `Qwen2.5-1.5B-Instruct`** com o mesmo roteiro (detalhes em `Prompt_Engineering.md`, seção 9, e `Evidencias_IA.md`).

### 10.9 Fontes consultadas
https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct · https://huggingface.co/csebuetnlp/mT5_multilingual_XLSum · (matriz e estimativas: julgamento da equipe, marcadas como tal)
