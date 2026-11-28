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
        "busca": "Camisa Santos III 26/27 Umbro",
        "incluir": ["iii", "3", "third", "preta", "preto"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "camisa i ", "camisa ii", "of.1", "of. 1", "oficial 1", "branca"
        ],
    },
    {
        "id": "mancity-i-25-26",
        "nome": "Man City Camisa I 25/26",
        "busca": "Camisa Manchester City I 25/26 Puma",
        "incluir": ["city"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "camisa ii", "camisa iii", "away", "third", "24/25", "26/27"
        ],
    },
    {
        "id": "mancity-ii-26-27",
        "nome": "Man City Camisa II 26/27",
        "busca": "Camisa Manchester City Away 26/27 Puma",
        "incluir": ["city", "away", "ii", "2"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "camisa i ", "home", "third", "24/25", "25/26"
        ],
    },
    {
        "id": "bragantino-third",
        "nome": "Red Bull Bragantino Third",
        "busca": "Camisa Red Bull Bragantino III 2026 Puma",
        "incluir": ["iii", "3", "third"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "camisa i ", "camisa ii", "home", "away", "2025", "24/25", "new balance"
        ],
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
    "dafiti",
    "decathlon",
    "mercado livre",
]


def limpar_preco(preco_str):
    if not preco_str:
        return 99999.99
    numeros = re.sub(r"[^\d,]", "", str(preco_str)).replace(",", ".")
    try:
        return float(numeros)
    except ValueError:
        return 99999.99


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
    if "dafiti" in low:
        return "Dafiti"
    if "decathlon" in low:
        return "Decathlon"
    if "mercado livre" in low:
        return "Mercado Livre"
    return loja_original


def titulo_valido(titulo, camisa):
    t = f" {titulo.lower()} "
    if any(proibida in t for proibida in camisa.get("excluir", [])):
        return False
    obrigatorias = camisa.get("incluir", [])
    if obrigatorias and not any(req in t for req in obrigatorias):
        return False
    return True


def link_valido(url):
    if not url or not isinstance(url, str):
        return False
    u = url.strip()
    if not (u.startswith("http://") or u.startswith("https://")):
        return False
    if "andrvss.github.io" in u:
        return False
    return True


def extrair_ofertas_de_item(item, camisa, ofertas_filtradas):
    loja_original = item.get("source", "")
    loja_lower = loja_original.lower()
    link_item = item.get("link", "")

    if link_valido(link_item) and any(alvo in loja_lower for alvo in LOJAS_ALVO):
        nome_loja = normalizar_loja(loja_original)
        preco_bruto = item.get("price", "").replace("agora", "").strip()
        valor_num = limpar_preco(preco_bruto)

        if 0 < valor_num < 99999.99:
            if (
                nome_loja not in ofertas_filtradas
                or valor_num < ofertas_filtradas[nome_loja]["valor_num"]
            ):
                ofertas_filtradas[nome_loja] = {
                    "loja": nome_loja,
                    "preco_texto": preco_bruto if "R$" in preco_bruto else f"R$ {preco_bruto}",
                    "valor_num": valor_num,
                    "link": link_item.strip(),
                }

    # Extrai sub-ofertas / vendedores secundários quando presentes no payload do Serper
    for chave_lista in ["stores", "offers", "sellers", "shopping_results", "variants"]:
        sub_lista = item.get(chave_lista)
        if isinstance(sub_lista, list):
            for sub in sub_lista:
                if not isinstance(sub, dict):
                    continue
                sub_titulo = sub.get("title") or item.get("title", "")
                if not titulo_valido(sub_titulo, camisa):
                    continue
                sub_loja = sub.get("source") or sub.get("store") or sub.get("seller") or ""
                sub_loja_low = sub_loja.lower()
                sub_link = sub.get("link") or link_item
                if not link_valido(sub_link):
                    continue
                if any(alvo in sub_loja_low for alvo in LOJAS_ALVO):
                    nome_sub = normalizar_loja(sub_loja)
                    preco_raw = str(sub.get("price") or sub.get("extracted_price") or "").replace("agora", "").strip()
                    val_sub = limpar_preco(preco_raw)
                    if 0 < val_sub < 99999.99:
                        if (
                            nome_sub not in ofertas_filtradas
                            or val_sub < ofertas_filtradas[nome_sub]["valor_num"]
                        ):
                            ofertas_filtradas[nome_sub] = {
                                "loja": nome_sub,
                                "preco_texto": preco_raw if "R$" in preco_raw else f"R$ {preco_raw}",
                                "valor_num": val_sub,
                                "link": sub_link.strip(),
                            }


def buscar_precos():
    if not API_KEY:
        raise RuntimeError("A variável de ambiente SERPER_API_KEY não está definida.")

    resultados_finais = []
    url = "https://google.serper.dev/shopping"
    headers = {
        "X-API-KEY": API_KEY,
        "Content-Type": "application/json",
    }

    for camisa in CAMISAS:
        payload = {
            "q": camisa["busca"],
            "gl": "br",
            "hl": "pt-br",
            "num": 80,
        }
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        dados = response.json()

        shopping_items = dados.get("shopping", [])
        ofertas_filtradas = {}
        imagem_escolhida = ""

        for item in shopping_items:
            titulo = item.get("title", "")
            if not titulo_valido(titulo, camisa):
                continue

            if not imagem_escolhida and item.get("imageUrl"):
                imagem_escolhida = item.get("imageUrl", "")

            extrair_ofertas_de_item(item, camisa, ofertas_filtradas)

        lista_ordenada = sorted(
            ofertas_filtradas.values(), key=lambda x: x["valor_num"]
        )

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
