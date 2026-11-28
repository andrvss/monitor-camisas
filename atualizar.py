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
        "busca": "Camisa Santos III Umbro masculina",
        "obrigatorias_all": ["santos"],
        "incluir_any": ["iii", "3", "third", "preta", "preto"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "manga longa", "long sleeve",
            "camisa i", "camisa ii", "of.1", "of. 1", "oficial 1", "branca",
            "blaze", "2023", "2024", "23/24"
        ],
    },
    {
        "id": "mancity-i-25-26",
        "nome": "Man City Camisa I 25/26",
        "busca": "Camisa Manchester City I 25/26 Puma",
        "obrigatorias_all": ["city"],
        "incluir_any": ["25/26", "home", "i ", "1 ", "azul"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "manga longa", "long sleeve",
            "camisa ii", "camisa iii", "away", "third", "24/25", "26/27"
        ],
    },
    {
        "id": "mancity-ii-25-26",
        "nome": "Man City Camisa II",
        "busca": "Camisa Manchester City II Puma masculina",
        "obrigatorias_all": ["city"],
        "incluir_any": ["ii", "away", "preta", "preto"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "manga longa", "long sleeve",
            "camisa i", "camisa iii", "home", "third", "24/25", "amarelo", "amarela"
        ],
    },
    {
        "id": "bragantino-third",
        "nome": "Red Bull Bragantino Third",
        "busca": "Camisa Red Bull Bragantino Third Puma",
        "obrigatorias_all": ["bragantino"],
        "incluir_any": ["iii", "3", "third"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "manga longa", "long sleeve",
            "camisa i", "camisa ii", "bragantino ii", "home", "away",
            "2025", "24/25", "new balance"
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
]

PRECO_MIN = 110.00
PRECO_MAX = 650.00


def limpar_preco(preco_str):
    if not preco_str:
        return None
    match = re.search(r"R\$\s*([\d\.]+,\d{2})", str(preco_str))
    if match:
        bruto = match.group(1).replace(".", "").replace(",", ".")
    else:
        numeros = re.sub(r"[^\d,]", "", str(preco_str)).replace(",", ".")
        bruto = numeros
    try:
        val = float(bruto)
        if PRECO_MIN <= val <= PRECO_MAX:
            return round(val, 2)
        return None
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
    if any(proibida in t for proibida in camisa.get("excluir", [])):
        return False
    for obr in camisa.get("obrigatorias_all", []):
        if obr not in t:
            return False
    any_list = camisa.get("incluir_any", [])
    if any_list and not any(req in t for req in any_list):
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
            "num": 60,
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

            link_item = item.get("link", "")
            if not link_valido(link_item):
                continue

            loja_original = item.get("source", "")
            if any(alvo in loja_original.lower() for alvo in LOJAS_ALVO):
                nome_loja = normalizar_loja(loja_original)
                valor_num = limpar_preco(item.get("price", ""))
                if valor_num is None:
                    continue

                if (
                    nome_loja not in ofertas_filtradas
                    or valor_num < ofertas_filtradas[nome_loja]["valor_num"]
                ):
                    ofertas_filtradas[nome_loja] = {
                        "loja": nome_loja,
                        "preco_texto": formatar_reais(valor_num),
                        "valor_num": valor_num,
                        "link": link_item.strip(),
                    }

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
