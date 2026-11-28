import json
import os
import re
from datetime import datetime, timezone, timedelta
import requests

API_KEY = os.environ.get("SERPER_API_KEY")

CAMISAS = [
    {
        "id": "santos-iii",
        "nome": "Santos Camisa III",
        "busca": "Camisa Santos III Umbro",
        "obrigatorias": ["santos"],
        "excluir": ["infantil", "juvenil", "feminina", "baby", "goleiro", "camisa i ", "camisa ii", "branca"],
    },
    {
        "id": "mancity-i-25-26",
        "nome": "Man City Camisa I 25/26",
        "busca": "Camisa Manchester City I 25/26 Puma",
        "obrigatorias": ["city"],
        "excluir": ["infantil", "juvenil", "feminina", "baby", "goleiro", "camisa ii", "camisa iii", "away", "third", "pré-jogo", "pre-jogo"],
    },
    {
        "id": "mancity-ii-26-27",
        "nome": "Man City Camisa II 26/27",
        "busca": "Camisa Manchester City Away 26/27 Puma",
        "obrigatorias": ["city"],
        "excluir": ["infantil", "juvenil", "feminina", "baby", "goleiro", "camisa i ", "home", "third", "pré-jogo", "pre-jogo"],
    },
    {
        "id": "bragantino-third",
        "nome": "Red Bull Bragantino Third 2026",
        "busca": "Camisa Red Bull Bragantino Third 2026 Puma",
        "obrigatorias": ["bragantino"],
        "excluir": ["infantil", "juvenil", "feminina", "baby", "goleiro", "camisa i ", "camisa ii", "home", "away", "2025", "pré-jogo", "pre-jogo"],
    },
]

LOJAS_ALVO = [
    "netshoes",
    "centauro",
    "magalu",
    "magazine luiza",
    "futfanatics",
    "puma",
    "umbro",
    "santos store",
    "red bull",
    "amazon",
]


def limpar_preco(preco_str):
    if not preco_str:
        return None
    match = re.search(r"R\$\s*([\d\.]+,\d{2})", str(preco_str))
    bruto = match.group(1).replace(".", "").replace(",", ".") if match else re.sub(r"[^\d,]", "", str(preco_str)).replace(",", ".")
    try:
        val = round(float(bruto), 2)
        return val if 100.0 <= val <= 700.0 else None
    except ValueError:
        return None


def formatar_reais(valor_num):
    s = f"{valor_num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def normalizar_loja(loja_original):
    low = loja_original.lower()
    if "amazon" in low:
        return "Amazon.com.br"
    if "magazine" in low or "magalu" in low:
        return "Magalu"
    if "futfanatics" in low:
        return "FutFanatics"
    if "netshoes" in low:
        return "Netshoes"
    if "centauro" in low:
        return "Centauro"
    if "puma" in low:
        return "PUMA Brasil"
    if "umbro" in low:
        return "Umbro Brasil"
    if "santos" in low:
        return "Santos Store"
    if "red bull" in low:
        return "Red Bull Shop"
    return loja_original


def titulo_valido(titulo, camisa):
    t = f" {titulo.lower()} "
    if any(p in t for p in camisa.get("excluir", [])):
        return False
    return all(req in t for req in camisa.get("obrigatorias", []))


def link_valido(url):
    if not url or not isinstance(url, str):
        return False
    u = url.strip()
    return (u.startswith("http://") or u.startswith("https://")) and "andrvss.github.io" not in u


def buscar_precos():
    if not API_KEY:
        raise RuntimeError("A variável de ambiente SERPER_API_KEY não está definida.")

    headers = {
        "X-API-KEY": API_KEY,
        "Content-Type": "application/json",
    }
    resultados_finais = []

    for camisa in CAMISAS:
        resp = requests.post(
            "https://google.serper.dev/shopping",
            headers=headers,
            json={"q": camisa["busca"], "gl": "br", "hl": "pt-br", "num": 60},
            timeout=30,
        )
        resp.raise_for_status()
        dados = resp.json()

        ofertas_por_loja = {}
        imagem_escolhida = ""

        for item in dados.get("shopping", []):
            titulo = item.get("title", "")
            if not titulo_valido(titulo, camisa):
                continue

            if not imagem_escolhida and item.get("imageUrl"):
                imagem_escolhida = item.get("imageUrl", "")

            link_item = item.get("link", "")
            if not link_valido(link_item):
                continue

            loja_raw = item.get("source", "")
            if any(alvo in loja_raw.lower() for alvo in LOJAS_ALVO):
                valor_num = limpar_preco(item.get("price", ""))
                if valor_num is None:
                    continue
                nome_loja = normalizar_loja(loja_raw)
                if nome_loja not in ofertas_por_loja or valor_num < ofertas_por_loja[nome_loja]["valor_num"]:
                    ofertas_por_loja[nome_loja] = {
                        "loja": nome_loja,
                        "preco_texto": formatar_reais(valor_num),
                        "valor_num": valor_num,
                        "link": link_item.strip(),
                    }

        lista_ordenada = sorted(ofertas_por_loja.values(), key=lambda x: x["valor_num"])

        resultados_finais.append(
            {
                "id": camisa["id"],
                "nome": camisa["nome"],
                "imagem": imagem_escolhida,
                "melhor_oferta": lista_ordenada[0] if lista_ordenada else None,
                "outras_lojas": lista_ordenada[1:] if len(lista_ordenada) > 1 else [],
            }
        )

    fuso_br = timezone(timedelta(hours=-3))
    agora_br = datetime.now(fuso_br)

    saida = {
        "atualizado_em": agora_br.strftime("%d/%m/%Y às %H:%M"),
        "camisas": resultados_finais,
    }

    with open("precos.json", "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    buscar_precos()
