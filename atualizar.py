import json
import os
import re
from datetime import datetime
import requests

API_KEY = os.environ.get("SERPER_API_KEY")

CAMISAS = [
    {
        "id": "santos-iii-25-26",
        "nome": "Santos Camisa III 25/26",
        "busca": "Camisa Santos III 25/26 Umbro Masculina",
    },
    {
        "id": "mancity-i-25-26",
        "nome": "Man City Camisa I 25/26",
        "busca": "Camisa Manchester City I 25/26 Puma Masculina",
    },
    {
        "id": "mancity-ii-25-26",
        "nome": "Man City Camisa II 25/26",
        "busca": "Camisa Manchester City II 25/26 Puma Masculina",
    },
    {
        "id": "bragantino-iii-25-26",
        "nome": "Red Bull Bragantino Camisa III 25/26",
        "busca": "Camisa Red Bull Bragantino III 25/26 Puma Masculina",
    },
]

LOJAS_ALVO = [
    "netshoes",
    "centauro",
    "magalu",
    "magazine luiza",
    "futfanatics",
    "puma",
]


def limpar_preco(preco_str):
    if not preco_str:
        return 99999.99
    numeros = re.sub(r"[^\d,]", "", str(preco_str)).replace(",", ".")
    try:
        return float(numeros)
    except ValueError:
        return 99999.99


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
            "num": 20,
        }
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        dados = response.json()

        shopping_items = dados.get("shopping", [])
        ofertas_filtradas = {}

        for item in shopping_items:
            loja_original = item.get("source", "")
            loja_lower = loja_original.lower()

            if any(alvo in loja_lower for alvo in LOJAS_ALVO):
                nome_loja = "Magalu" if "magazine" in loja_lower else loja_original
                valor_num = limpar_preco(item.get("price", ""))

                if (
                    nome_loja not in ofertas_filtradas
                    or valor_num < ofertas_filtradas[nome_loja]["valor_num"]
                ):
                    ofertas_filtradas[nome_loja] = {
                        "loja": nome_loja,
                        "preco_texto": item.get("price", ""),
                        "valor_num": valor_num,
                        "link": item.get("link", "#"),
                    }

        lista_ordenada = sorted(
            ofertas_filtradas.values(), key=lambda x: x["valor_num"]
        )
        imagem_url = (
            shopping_items[0].get("imageUrl", "") if shopping_items else ""
        )

        resultados_finais.append(
            {
                "id": camisa["id"],
                "nome": camisa["nome"],
                "imagem": imagem_url,
                "melhor_oferta": lista_ordenada[0] if lista_ordenada else None,
                "outras_lojas": lista_ordenada[1:] if len(lista_ordenada) > 1 else [],
            }
        )

    saida = {
        "atualizado_em": datetime.now().strftime("%d/%m/%Y às %H:%M"),
        "camisas": resultados_finais,
    }

    with open("precos.json", "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    buscar_precos()
