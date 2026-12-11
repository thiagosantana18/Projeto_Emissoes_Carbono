"""
Formato por SEÇÕES: saída estruturada em texto ("RESUMO: …", "PONTOS-CHAVE: …") para modelos pequenos.

Por que não JSON na IA local: um modelo de ~0,5 B parâmetros erra aspas, vírgulas e chaves com frequência; "TÍTULO: texto" é muito
mais fácil de seguir. O leitor abaixo é TOLERANTE (maiúsculas, acentos, negrito markdown, listas com -, •, números) e NUNCA falha por
formato: se não achar as seções, usa o texto inteiro como resumo e avisa. Os dicionários devolvidos têm as mesmas chaves do formato JSON.
"""
from __future__ import annotations

import re
import unicodedata

CHAVES = {
    "resumo executivo": "RESUMO", "resumo": "RESUMO", "resumo parcial": "RESUMO_PARCIAL",
    "pontos-chave": "PONTOS", "pontos chave": "PONTOS", "pontos": "PONTOS",
    "riscos e oportunidades": "RISCOS", "riscos": "RISCOS", "oportunidades": "RISCOS",
    "recomendacoes": "RECS", "recomendacao": "RECS", "lacunas": "LACUNAS",
    "fontes citadas": "FONTES", "fontes": "FONTES",
    "resposta": "RESPOSTA", "confianca": "CONFIANCA",
    "destaques": "DESTAQUES", "alertas de dados": "ALERTAS", "alertas": "ALERTAS",
}
_PAD = "|".join(sorted((re.escape(k) for k in CHAVES), key=len, reverse=True))
_RE_TITULO = re.compile(rf"^(?P<t>{_PAD})\s*(?::\s*(?P<resto>.*))?$")
_RE_MARCADOR = re.compile(r"^\s*(?:[-•*–]+|\d{1,2}[.)])\s+")


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def dividir(texto: str) -> dict:
    """Quebra o texto em seções {CHAVE_CANÔNICA: [linhas]}. Linhas antes do primeiro título são ignoradas."""
    secoes: dict = {}
    atual = None
    for linha in (texto or "").splitlines():
        bruta = linha.strip()
        if not bruta:
            continue
        limpa = re.sub(r"^[#>\s]+", "", bruta.replace("**", "").replace("__", ""))
        m = _RE_TITULO.match(sem_acento(limpa).lower())
        if m:
            atual = CHAVES[m.group("t")]
            secoes.setdefault(atual, [])
            resto = limpa[m.start("resto"):].strip() if m.group("resto") else ""
            if resto:
                secoes[atual].append(resto)
        elif atual is not None:
            secoes[atual].append(bruta)
    return secoes


def _itens(linhas, maximo: int = 12) -> list:
    saida = []
    for l in linhas or []:
        t = _RE_MARCADOR.sub("", l).strip()
        if t:
            saida.append(t)
    return saida[:maximo]


def _ids_doc(texto: str) -> list:
    return list(dict.fromkeys(re.findall(r"\b([dpr]\d{1,3})\b", texto.lower())))


def _ids_ctx(texto: str) -> list:
    return list(dict.fromkeys(i.upper() for i in re.findall(r"\b([esn]\d{1,2})\b", texto.lower())))


def _ods(texto: str):
    m = re.search(r"ods\s*[:\-]?\s*(12|13)\b", sem_acento(texto).lower())
    return m.group(1) if m else None


def _nivel(texto: str):
    m = re.match(r"^[\(\[]?\s*(alta|media|baixa)\s*[\)\]]?\s*[:\-–]?\s*(.*)$", sem_acento(texto).lower())
    return (m.group(1), texto[m.start(2):].strip()) if m else ("media", texto)


def _juntar(linhas) -> str:
    return " ".join(" ".join(l.split()) for l in (linhas or [])).strip()


def parse_sumario(texto: str) -> dict:
    s, avisos = dividir(texto), []
    resumo = _juntar(s.get("RESUMO"))
    pontos = _itens(s.get("PONTOS"))
    if not s:
        resumo = " ".join(texto.split())[:1500]
        avisos.append("A IA local respondeu fora do formato pedido: o texto foi usado como resumo (sem pontos-chave nem recomendações).")
    elif not resumo and pontos:
        resumo = " ".join(pontos[:2])
        avisos.append("A IA local não escreveu a seção RESUMO; o resumo foi montado a partir dos pontos-chave.")
    riscos = []
    for it in _itens(s.get("RISCOS"), 8):
        m = re.match(r"^(risco|oportunidade)\s*[:\-–]\s*(.*)$", sem_acento(it).lower())
        riscos.append({"tipo": m.group(1) if m else "outro", "descricao": it[m.start(2):].strip() if m else it, "fontes": _ids_doc(it)})
    recs = []
    for it in _itens(s.get("RECS"), 8):
        partes = re.split(r"\s+[—–]\s+|\s+-\s+|:\s+", it, maxsplit=1)
        recs.append({"acao": partes[0].strip(), "justificativa": partes[1].strip() if len(partes) > 1 else "", "ods": _ods(it)})
    lacunas = _itens(s.get("LACUNAS"), 6)
    tudo = " ".join([resumo, *pontos, *[r["descricao"] for r in riscos], *[r["acao"] + " " + r["justificativa"] for r in recs]])
    fontes = list(dict.fromkeys(_ids_doc(" ".join(s.get("FONTES", []))) + _ids_doc(tudo)))
    return {"resumo_executivo": resumo, "pontos_chave": pontos, "riscos_e_oportunidades": riscos, "recomendacoes": recs,
            "lacunas": lacunas, "fontes_citadas": fontes, "_avisos": avisos}


def parse_parcial(texto: str) -> dict:
    s, avisos = dividir(texto), []
    resumo = _juntar(s.get("RESUMO_PARCIAL") or s.get("RESUMO"))
    if not resumo:
        resumo = " ".join(texto.split())[:1200]
        avisos.append("Resumo parcial fora do formato: o texto foi usado como está.")
    pontos = _itens(s.get("PONTOS"), 8)
    return {"resumo_parcial": resumo, "pontos_chave": pontos,
            "fontes": list(dict.fromkeys(_ids_doc(" ".join(s.get("FONTES", []))) + _ids_doc(resumo + " ".join(pontos)))), "_avisos": avisos}


def parse_qa(texto: str) -> dict:
    s, avisos = dividir(texto), []
    resposta = _juntar(s.get("RESPOSTA"))
    if not s:
        resposta = " ".join(texto.split())[:1500]
        avisos.append("A IA local respondeu fora do formato pedido: o texto foi usado como resposta.")
    m = re.search(r"\b(alta|media|baixa)\b", sem_acento(_juntar(s.get("CONFIANCA"))).lower())
    return {"resposta": resposta, "confianca": m.group(1) if m else "baixa",
            "fontes_citadas": list(dict.fromkeys(_ids_doc(" ".join(s.get("FONTES", []))) + _ids_doc(resposta))),
            "lacunas": _itens(s.get("LACUNAS"), 5), "_avisos": avisos}


def parse_insights(texto: str) -> dict:
    s, avisos = dividir(texto), []
    if not s:
        avisos.append("A IA local respondeu fora do formato pedido: o texto foi usado como destaque único.")
        return {"destaques": [{"titulo": "Resposta da IA local", "detalhe": " ".join(texto.split())[:800]}], "riscos": [], "recomendacoes": [],
                "alertas_de_dados": [], "fontes_citadas": _ids_ctx(texto), "_avisos": avisos}
    destaques = []
    for it in _itens(s.get("DESTAQUES"), 6):
        p = re.split(r"\s+[—–]\s+|:\s+", it, maxsplit=1)
        destaques.append({"titulo": p[0].strip()[:120], "detalhe": p[1].strip() if len(p) > 1 else it})
    riscos = []
    for it in _itens(s.get("RISCOS"), 6):
        g, desc = _nivel(it)
        riscos.append({"descricao": desc, "gravidade": g})
    recs = []
    for it in _itens(s.get("RECS"), 6):
        prio, resto = _nivel(it)
        impacto = re.search(r"impacto(?:\s+esperado)?\s*:\s*(.*?)(?:\s+[—–]\s+|$)", resto, flags=re.IGNORECASE)
        partes = re.split(r"\s+[—–]\s+", resto)
        recs.append({"acao": partes[0].strip(), "justificativa": partes[1].strip() if len(partes) > 1 and not partes[1].lower().startswith("impacto") else "",
                     "impacto_esperado": impacto.group(1).strip() if impacto else "", "prioridade": prio, "ods": _ods(it)})
    tudo = " ".join(texto.split())
    return {"destaques": destaques, "riscos": riscos, "recomendacoes": recs, "alertas_de_dados": _itens(s.get("ALERTAS"), 6),
            "fontes_citadas": list(dict.fromkeys(_ids_ctx(" ".join(s.get("FONTES", []))) + _ids_ctx(tudo))), "_avisos": avisos}


PARSERS = {"sumario": parse_sumario, "parcial": parse_parcial, "qa": parse_qa, "insights": parse_insights}
