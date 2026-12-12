# Model Report (TDSP)

Modelos e métodos usados no projeto, como foram avaliados e o que ainda não foi medido.
Resumo: **3 componentes de modelagem** + 1 componente de recuperação, cada um escolhido pelo menor custo que resolve a tarefa.

| Componente | Tarefa | Tipo | Roda | Avaliação | Situação |
|---|---|---|---|---|---|
| Previsão de emissões (tendência + sazonalidade) | prever os próximos meses | estatístico, transparente | local | backtest com origem móvel: **MAPE 3,53%** | ✅ medido (dados sintéticos) |
| DistilBERT multilíngue de sentimento | classificar manchetes | encoder pequeno (Hugging Face) | local, CPU, offline | gabarito humano (≥ 50 itens) | ⏳ implementado; qualidade **não medida** |
| **IA local de resumos (Qwen2.5-0.5B-Instruct)** | resumir, responder, recomendar | LLM generativo pequeno (Hugging Face) | local, CPU, offline | fidelidade automática + leitura humana + linha de base | 🟡 **executado 1× em 11/12/2026**: pipeline ok e respostas numéricas boas; **resumos e insights com qualidade insuficiente** (ver seção 3) |
| LLM online (OpenAI/Anthropic) — **opcional** | as mesmas tarefas | LLM generativo via API | provedor | idem | ⏳ implementado; testado com HTTP simulado; não executado com provedor real |
| Recuperação BM25 | achar os trechos relevantes para uma pergunta | lexical, sem embeddings | local | testes unitários (relevância, abstenção) | ✅ testado; sem conjunto de perguntas de referência |

## 1. Previsão de emissões
**Dados:** série mensal do total de emissões (24 meses, 2024-10 a 2026-09), a partir de 216 registros **sintéticos**.
**Métodos comparados** (`Code/esg_core/previsao.py`, só NumPy/pandas): *ingênuo* (repete o último mês); *sazonal ingênuo* (repete o mesmo mês do ano anterior);
*tendência + sazonalidade* (regressão linear + índice sazonal multiplicativo por mês, ajustados em 3 iterações).
**Validação:** *backtest* com origem móvel — treina com os primeiros k meses (k ≥ 12) e prevê 3 meses; 10 origens × 3 meses = 30 previsões por método.

| Método | MAPE | RMSE (kgCO2e) | Previsões avaliadas |
|---|---|---|---|
| tendencia_sazonal | 3,53% | 1.585,53 | 30 |
| sazonal_ingenuo | 3,94% | 1.340,68 | 30 |
| ingenuo | 4,69% | 1.660,99 | 30 |

**Melhor método:** `tendencia_sazonal` — meta do projeto (MAPE < 15%) **atingida**.
**Previsão final (próximos 6 meses)** e faixa aproximada (faixa aproximada (±6.4%) a partir da dispersão dos erros do backtest):

| Mês | Previsto (kgCO2e) | Faixa |
|---|---|---|
| 2026-10 | 29.400,91 | 27.509,53 a 31.292,29 |
| 2026-11 | 31.395,18 | 29.375,51 a 33.414,86 |
| 2026-12 | 31.322,31 | 29.307,32 a 33.337,29 |
| 2027-01 | 32.937,41 | 30.818,53 a 35.056,29 |
| 2027-02 | 31.947,41 | 29.892,21 a 34.002,60 |
| 2027-03 | 31.380,87 | 29.362,12 a 33.399,62 |

**Como interpretar (honestidade):** a série é sintética, gerada com tendência + sazonalidade + ruído — exatamente a estrutura que o método modela. O MAPE baixo **demonstra que o método e o código funcionam**,
não que o projeto preveja bem uma empresa real. Com 24 meses há só 2 ciclos sazonais. A faixa é aproximada (assume erros com dispersão estável). Substitua a amostra por dados reais (POST /emissoes, upload) e rode de novo.
**Não foram usados** Prophet/SARIMA: com 24 pontos eles acrescentam parâmetros sem ganho demonstrável, e a linha de base transparente é mais fácil de auditar. Reavaliar com ≥ 36 meses de dados reais.

## 2. Sentimento (modelo local)
`lxyuan/distilbert-base-multilingual-cased-sentiments-student` (ver `Docs/Project/LLM_Model_Selection.md`). Rótulos positivo/neutro/negativo; ≈135 M de parâmetros; Apache-2.0.
O cartão do modelo reporta 88,29% de concordância com o modelo "professor" — **não** acurácia contra humanos. Avaliação prevista: rotular `Data/processed/avaliacao/sentimento_gold_template.csv` (≥ 50 manchetes reais)
e rodar `python Code/llm/avaliar_sentimento.py avaliar` (acurácia, F1 por classe, matriz de confusão; código testado). Resultado: **pendente**.

## 3. IA local de resumos, perguntas e insights (LLM online opcional)
**Modelo padrão:** `Qwen/Qwen2.5-0.5B-Instruct` (0,49 B parâmetros; português incluído), executado localmente com Transformers + PyTorch em CPU, offline após um download único (~1 GB). O modelo de sentimento já existente (DistilBERT) é um classificador e **não gera texto**,
por isso um modelo generativo foi escolhido à parte (`LLM_Model_Selection.md`, seção 10). **Provedores online** (OpenAI, Anthropic) ficam opcionais, com a mesma interface.
**"Modelo" = prompt + leitor + validação:** o comportamento depende do perfil de prompt para modelos pequenos (formato por seções, regras curtas), do leitor tolerante de seções, da conferência de fidelidade e dos limites de capacidade (`Prompt_Engineering.md`, seção 5.1).
**Capacidade e limites (configuráveis):**
| Limite | Padrão | Efeito |
|---|---|---|
| Texto por geração | 6.000 caracteres | acima disso, *map-reduce* |
| Lotes por resumo | 6 | acima da capacidade (≈ 30.600 caracteres) o texto é antes reduzido às frases mais representativas |
| Resposta | 700 tokens | evita respostas intermináveis |
| Contexto de entrada | 6.144 tokens | recusa prompts maiores com mensagem clara |
| Tempo por geração | 240 s | 504 `IA_TEMPO_LIMITE` |
| Gerações em fila | 3 | acima disso 429 `MODELO_OCUPADO` |
**Tamanho dos prompts (execução real):** o prompt v2 com 15 manchetes usou **1.213 tokens de entrada** (o v1, 414); as respostas tiveram de 61 a 700 tokens (700 = teto).
**Linha de base sem IA** (resumo extrativo dos títulos das mesmas 15 manchetes reais da coleta de 12/11/2026 — saída real, sem modelo):
> - COP31 chega ao quarto dia com despedida de Lula e debates sobre cidades resilientes
> - Filantropia promete US$ 88 milhões ao fundo brasileiro de florestas na COP31
> - COP31 caminha para ser a maior da história; Brasil tem a 2ª maior delegação

**Primeira execução real (11/12/2026, IA local em CPU, `Scripts/gerar_evidencias_ia.py --comparar-prompts`)** — saídas completas e análise em `Docs/Project/Evidencias_IA.md`:
| Tarefa | Resultado observado | Avaliação |
|---|---|---|
| Resumo de 15 manchetes (prompt v2) | copiou o exemplo fictício do prompt ("empresa fictícia Alfa… 12%"), generalizou e inventou atribuições | ❌ reprovado (a verificação sinalizou o número `12`) |
| Resumo de 15 manchetes (prompt v1, texto livre) | listou as manchetes quase como estão; inventou "(Exame Nacional de Saúde)" | 🟡 mais fiel que o v2; a verificação deu falso positivo na numeração da lista |
| Resumo do texto dos ODS (10.663 caracteres) | `IA_TEMPO_LIMITE` após 240 s | ❌ não gerado |
| Pergunta numérica (atividade que mais emite) | "diesel (frota) 57,6% … 394.940,64 kgCO2e" | ✅ correta, números exatos |
| Pergunta sobre notícias (neutralidade climática) | resposta genérica, sem fontes | ❌ sem base nas manchetes (selo "fidelidade ✅" enganoso) |
| Pergunta fora do que foi coletado (meta 13.2) | respondeu sobre ODM/ODS com confiança "alta" | ❌ deveria abster-se |
| Pergunta de controle (bolo de cenoura) | recusou sem chamar o modelo | ✅ |
| Insights sobre emissões | números dos destaques corretos; riscos = linhas de emissão mensal; recomendações genéricas; 700 tokens (teto) | 🟡 parcial |

**Conclusões (uma execução; sem avaliação humana formal):**
- **O encanamento funciona** na máquina do usuário e a verificação automática detectou um número inventado.
- **O modelo de 0,5 B é bom em copiar números de um contexto estruturado e fraco em resumir, inferir e abster-se.** Para resumos e insights, tratar a saída como **rascunho a revisar**.
- **A verificação tem limites:** não detecta invenção textual nem resposta genérica sem fonte ("fidelidade ✅" ≠ correto), dá falso positivo em numeração de listas, e a confiança declarada pelo modelo não é confiável.
- **O exemplo fictício do prompt local foi copiado pelo modelo**; com este tamanho de modelo, o prompt mais simples (v1) foi mais fiel (n = 1).
- **Tempo:** um texto de ~10 mil caracteres excedeu 240 s numa geração (tempos não foram registrados).

**Pendente:** avaliação humana (1–5) das saídas; registrar tempos e memória; repetir com prompt sem exemplo; repetir com `ESG_LOCAL_MODEL=Qwen/Qwen2.5-1.5B-Instruct`; gabarito de sentimento. Ações propostas em `Evidencias_IA.md` (seção 4).
**Verificado por testes automatizados (146 executados e aprovados):** motor local (carga, fila, timeout, memória), o código que fala com `transformers`/`torch` (contra módulos falsos), o leitor de seções, e o fluxo completo sobre os textos reais com um motor simulado — o que **não** cobre a qualidade do modelo real, agora observada acima.

## 4. Recuperação (BM25)
Índice lexical sobre título + texto, sem acentos, com radicalização simples do português (emissões/emissão). Documentos: corpus coletado (28 documentos) + texto de contexto das emissões.
Sem trechos relevantes, o LLM não é chamado. **Limite observado na execução real:** o BM25 devolve qualquer documento com ao menos um termo em comum (não há limiar de relevância); a pergunta sobre a meta 13.2 recuperou a introdução dos ODS e o modelo respondeu com confiança "alta" em vez de abster-se. Limitações: busca por palavras (não por significado) — sinônimos podem falhar; evolução natural: *embeddings* quando o corpus crescer.

## 5. IA responsável
- **Transparência:** toda saída de IA mostra provedor, modelo, versão do prompt, tokens, fontes e resultado da verificação.
- **Humano no circuito:** a IA recomenda; quem decide é o gestor. Alertas de dados (ex.: "dados sintéticos") são obrigatórios nos insights.
- **Privacidade:** com a IA local, os textos **não saem do computador**; com um provedor online (opcional) eles são enviados ao provedor. O histórico de auditoria não guarda a entrada.
- **Viés e cobertura:** corpus pequeno e de **uma única fonte de notícias**; resultados de sentimento e de resumo refletem essa fonte.
- **Limitações observadas (execução real):** invenção de atribuições e cópia do exemplo do prompt em resumos; confiança declarada não confiável; verificação sem cobertura de afirmações qualitativas. Por isso as saídas da IA local são **rascunhos a revisar**.
- **Reprodutibilidade:** seed fixa no gerador sintético; versão de prompt e modelo registradas; cache por hash.

## 6. Reprodução
```bash
python Code/data_acquisition/generate_sample_emissions.py   # amostra sintética (seed 42)
python -c "import sys; sys.path.insert(0,'Code'); from esg_core import data_access as d; from esg_core.previsao import prever_emissoes; print(prever_emissoes(d.carregar_emissoes())['metodos'])"
python Code/llm/avaliar_sentimento.py avaliar              # após rotular o gabarito
python Code/llm/baixar_modelo.py --resumo                  # uma vez, com internet (~1 GB)
python Code/llm/verificar_ia_local.py --completo           # IA local: carga, memória, velocidade, resumo de texto real
python Scripts/gerar_evidencias_ia.py --comparar-prompts   # evidências (IA local; --provedor openai|anthropic para online)
```
