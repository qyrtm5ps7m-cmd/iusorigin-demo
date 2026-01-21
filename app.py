import json
import re
from pathlib import Path
import streamlit as st

ENGINE = json.loads(Path("engine.json").read_text(encoding="utf-8"))

TOKEN_RE = re.compile(
    r"\s*(?:(AND|OR|NOT)|(\()|(\))|(==)|('(?:\\'|[^'])*')|(true|false)|([A-Za-z_][A-Za-z0-9_]*)|(.))",
    re.IGNORECASE,
)

class ParseError(Exception):
    pass

def tokenize(expr: str):
    pos = 0
    tokens = []
    while pos < len(expr):
        m = TOKEN_RE.match(expr, pos)
        if not m:
            raise ParseError(f"Tokenization failed at position {pos}")
        op, lpar, rpar, eq, s, b, ident, other = m.groups()
        pos = m.end()
        if other:
            raise ParseError(f"Unexpected character: {other}")
        if op:
            tokens.append(("OP", op.upper()))
        elif lpar:
            tokens.append(("LPAR", "("))
        elif rpar:
            tokens.append(("RPAR", ")"))
        elif eq:
            tokens.append(("EQ", "=="))
        elif s:
            tokens.append(("STR", s[1:-1].replace("\\'", "'")))
        elif b:
            tokens.append(("BOOL", b.lower() == "true"))
        elif ident:
            tokens.append(("ID", ident))
    tokens.append(("EOF", None))
    return tokens

def parse(tokens):
    i = 0
    def peek():
        return tokens[i]
    def consume(expected_type=None, expected_value=None):
        nonlocal i
        t = tokens[i]
        if expected_type and t[0] != expected_type:
            raise ParseError(f"Expected {expected_type} got {t}")
        if expected_value and t[1] != expected_value:
            raise ParseError(f"Expected {expected_value} got {t}")
        i += 1
        return t

    def parse_expr():
        return parse_or()

    def parse_or():
        node = parse_and()
        while peek()[0] == "OP" and peek()[1] == "OR":
            consume("OP", "OR")
            rhs = parse_and()
            node = ("OR", node, rhs)
        return node

    def parse_and():
        node = parse_not()
        while peek()[0] == "OP" and peek()[1] == "AND":
            consume("OP", "AND")
            rhs = parse_not()
            node = ("AND", node, rhs)
        return node

    def parse_not():
        if peek()[0] == "OP" and peek()[1] == "NOT":
            consume("OP", "NOT")
            inner = parse_not()
            return ("NOT", inner)
        return parse_atom()

    def parse_atom():
        if peek()[0] == "LPAR":
            consume("LPAR")
            node = parse_expr()
            consume("RPAR")
            return node
        if peek()[0] == "BOOL":
            val = consume("BOOL")[1]
            return ("LIT", val)
        if peek()[0] == "ID":
            left = consume("ID")[1]
            if peek()[0] == "EQ":
                consume("EQ")
                t = peek()
                if t[0] in ("BOOL", "STR"):
                    right = consume(t[0])[1]
                    return ("EQ", ("VAR", left), ("LIT", right))
                if t[0] == "ID":
                    right = consume("ID")[1]
                    return ("EQ", ("VAR", left), ("VAR", right))
                raise ParseError(f"Unexpected token in comparison: {t}")
            return ("VAR", left)
        raise ParseError(f"Unexpected token: {peek()}")

    ast = parse_expr()
    if peek()[0] != "EOF":
        raise ParseError("Extra tokens after valid expression")
    return ast

def eval_ast(ast, ctx):
    t = ast[0]
    if t == "LIT":
        return ast[1]
    if t == "VAR":
        return ctx.get(ast[1])
    if t == "EQ":
        return eval_ast(ast[1], ctx) == eval_ast(ast[2], ctx)
    if t == "NOT":
        return not bool(eval_ast(ast[1], ctx))
    if t == "AND":
        return bool(eval_ast(ast[1], ctx)) and bool(eval_ast(ast[2], ctx))
    if t == "OR":
        return bool(eval_ast(ast[1], ctx)) or bool(eval_ast(ast[2], ctx))
    raise ValueError(f"Unknown AST node: {t}")

def eval_when(expr: str, ctx: dict) -> bool:
    tokens = tokenize(expr)
    ast = parse(tokens)
    return bool(eval_ast(ast, ctx))

def decide(inputs: dict, engine: dict) -> dict:
    if "nascimento_em_ou_apos_1978_04_01" in inputs:
        inputs["nascimento_antes_1978_04_01"] = not bool(inputs["nascimento_em_ou_apos_1978_04_01"])
    rules = sorted(engine["rules"], key=lambda r: r.get("priority", 0), reverse=True)
    for r in rules:
        if eval_when(r["when"], inputs):
            out = dict(r["then"])
            out["rule_id"] = r["id"]
            return out
    return {"direito": "NAO_DETERMINADO", "via": None, "acao": "COLETAR_MAIS_INFORMACOES", "explicacao": "Sem regra aplicavel.", "rule_id": None}

st.set_page_config(page_title="IusOrigin • Diagnóstico", page_icon="🇵🇹", layout="centered")
st.title("🇵🇹 Diagnóstico de Nacionalidade Portuguesa (Filhos)")
st.caption("Protótipo informativo baseado em regras. Não substitui aconselhamento jurídico.")

with st.form("diagnostico"):
    col1, col2 = st.columns(2)
    with col1:
        mae_portuguesa = st.toggle("Mãe portuguesa?", value=False)
    with col2:
        pai_portugues = st.toggle("Pai português?", value=False)

    pais_casados = st.toggle("Pais casados na data do registro?", value=False)

    declarou = st.selectbox("Quem declarou o nascimento no registro?", ["MAE", "PAI", "OUTRO", "NAO_SEI"], index=3)

    registro_antes_1 = st.toggle("Registro feito antes de completar 1 ano?", value=False)

    nasceu_apos_1978 = st.toggle("Nasceu em ou após 01/04/1978?", value=True)

    filiacao_pai = st.toggle("Filiação paterna estabelecida (pai consta corretamente)?", value=True)
    filiacao_mae = st.toggle("Filiação materna estabelecida (mãe consta corretamente)?", value=True)

    submit = st.form_submit_button("Analisar")

if submit:
    inputs = {
        "mae_portuguesa": mae_portuguesa,
        "pai_portugues": pai_portugues,
        "pais_casados_no_registro": pais_casados,
        "declarou_nascimento": declarou,
        "registro_antes_1_ano": registro_antes_1,
        "nascimento_em_ou_apos_1978_04_01": nasceu_apos_1978,
        "filiacao_paterna_estabelecida": filiacao_pai,
        "filiacao_materna_estabelecida": filiacao_mae
    }
    result = decide(inputs, ENGINE)

    st.subheader("Resultado")
    st.write(f"**Direito:** {result['direito']}")
    st.write(f"**Via:** {result['via'] if result['via'] else '-'}")
    st.write(f"**Ação:** {result['acao'] if result['acao'] else '-'}")
    st.info(result.get("explicacao", ""))

    with st.expander("Detalhes (debug)"):
        st.json({"inputs": inputs, "result": result})
