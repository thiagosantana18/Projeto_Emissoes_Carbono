# Coleta real de notícias (12/11/2026)

Registro da primeira coleta **real** de manchetes feita pelo usuário com `Code/data_acquisition/scrape_noticias_esg.py`, que substituiu a amostra de 18 manchetes que acompanhava o projeto. Os números abaixo foram calculados a partir do arquivo enviado (`noticias_esg.csv`) com as mesmas definições do relatório de qualidade do projeto.

## 1. Resumo
| Item | Valor |
|---|---|
| Manchetes coletadas | **40** |
| Fonte | exame.com (seção ESG) — **fonte única** |
| Momento da coleta | 2026-11-12 10:38:41 (uma única coleta) |
| Colunas | `titulo`, `data_publicacao`, `url_materia`, `data_coleta`, `fonte`, `resumo`, `tags` |
| Tamanho do título (caracteres) | mín. 39 · mediana 79.5 · máx. 100 |

## 2. Verificações de qualidade
| Verificação | Resultado | Detalhe |
|---|---|---|
| Títulos duplicados | ✅ | 0 |
| URLs duplicadas | ✅ | 0 |
| URLs apontam para a matéria (não para a listagem) | ✅ | 0 apontam para listagem — **o achado da amostra antiga foi resolvido** |
| ≥ 80% com data de publicação | ❌ | **40 de 40 (100%) sem `data_publicacao`**: a página de listagem não a expõe e o coletor deixa o campo nulo, sem inventar (a data de coleta não é usada como data de publicação) |
| Linha fina (`resumo`) | 🟡 | 39 de 40 sem linha fina (97,5%) |
| Tags | 🟡 | 23 de 40 sem tag (57,5%); contagem: `clima` 10, `esg` 4, `emissoes` 1, `energia` 1, `carbono` 1 |

Resultado nas verificações de notícias do projeto: **2 de 3 aprovadas** (antes, com a amostra, eram 2 de 3 com a falha trocada: URLs). O relatório completo (emissões, ODS, corpus) deve ser regenerado com `python Scripts/gerar_relatorio_qualidade.py` na máquina do usuário, que tem os demais arquivos reais.

## 3. Achados e consequências
1. **Sem data de publicação:** o corpus guarda `data_publicacao` nula; "as notícias mais recentes" passa a seguir a ordem da coleta (não há ordenação por data real) e as fontes citadas não trazem data. Correção possível: ler a data na página de cada matéria (mais requisições, respeitando `robots.txt`).
2. **Rótulo de seção colado ao título (4 de 40):** manchetes como "ESG Natura gera R$ 86 bilhões…", "ESG Zurich…", "ESG Pele impressa…", "ESG Dá para reciclar…" trazem o rótulo "ESG" como prefixo — artefato do coletor (o *kicker* da matéria entrou no título). A tag `esg` (4) é só reflexo disso. Esse prefixo aparece nos resumos gerados pela IA. Correção possível: remover o *kicker* no coletor.
3. **Tema variado:** a seção ESG do portal traz também saúde/longevidade, inteligência artificial e cultura (ex.: "Na conta da longevidade, o presente também entra"; "Google aporta US$ 50 mil em IA brasileira…"). Não há filtro de relevância; esses itens entram no corpus e nos resumos.
4. **Tags por palavra-chave:** a maioria das manchetes de COP31 não recebe tag (as regras procuram termos como "clima" e "carbono"); as tags servem para filtrar, não para medir o tema.
5. **Fonte única** (exame.com): resumos e sentimento refletem a linha editorial de um só portal.
6. **Uso:** 15 manchetes (as primeiras do arquivo) alimentaram o resumo da execução real de 11/12/2026 (`Docs/Project/Evidencias_IA.md`).

## 4. Linha de base sem IA (resumo extrativo)
Calculada com o `resumo_extrativo` do projeto sobre os títulos das mesmas 15 manchetes da evidência (3 frases mais representativas por frequência de termos):
- COP31 chega ao quarto dia com despedida de Lula e debates sobre cidades resilientes
- Filantropia promete US$ 88 milhões ao fundo brasileiro de florestas na COP31
- COP31 caminha para ser a maior da história; Brasil tem a 2ª maior delegação

Sobre as 40 manchetes:
- COP31 caminha para ser a maior da história; Brasil tem a 2ª maior delegação
- Brasil ganha prêmio 'Raio do dia' na COP31 pelos mapas do caminho
- No primeiro dia de COP31, Noruega investe R$ 350 mi no Fundo Amazônia

> O resumo extrativo não inventa nada (só devolve frases existentes), mas também não sintetiza. Na execução real da IA local, essa linha de base foi mais confiável que o resumo gerado pelo modelo (ver `Evidencias_IA.md`).
