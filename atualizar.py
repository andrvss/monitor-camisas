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
        "incluir": ["iii", "3", "third", "preta", "preto"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "camisa i ", "camisa ii",
            "of.1", "of. 1", "oficial 1", "branca"
        ],
    },
    {
        "id": "mancity-i-25-26",
        "nome": "Man City Camisa I 25/26",
        "busca": "Camisa Manchester City I 25/26 Puma masculina",
        "incluir": ["city"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "camisa ii", "camisa iii",
            "away", "third", "24/25", "26/27"
        ],
    },
    {
        "id": "mancity-ii-26-27",
        "nome": "Man City Camisa II 26/27",
        "busca": "Camisa Manchester City Away 26/27 Puma masculina",
        "incluir": ["away", "ii", "2"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "camisa i ", "home",
            "third", "24/25", "25/26", "amarelo", "amarela"
        ],
    },
    {
        "id": "bragantino-third",
        "nome": "Red Bull Bragantino Third",
        "busca": "Camisa Red Bull Bragantino III Puma masculina",
        "incluir": ["iii", "3", "third"],
        "excluir": [
            "infantil", "juvenil", "feminina", "baby", "goleiro", "treino",
            "pré-jogo", "pre-jogo", "aquecimento", "camisa i ", "camisa ii",
            "home", "away", "2025", "24/25", "new balance"
        ],
    },
]

LOJAS_BUSCA = [
    ("Amazon.com.br", "amazon.com.br"),
    ("FutFanatics", "futfanatics.com.br"),
    ("Centauro", "centauro.com.br"),
    ("Netshoes", "netshoes.com.br"),
    ("PUMA Brasil", "br.puma.com"),
    ("Magalu", "magazineluiza.com.br"),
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
    match = re.search(r"R\$\s*([\d\.]+,\d{2})", str(preco_str))
    if match:
        bruto = match.group(1).replace(".", "").replace(",", ".")
    else:
        numeros = re.sub(r"[^\d,]", "", str(preco_str)).replace(",", ".")
        bruto = numeros
    try:
        val = float(bruto)
        return val if val > 10 else 99999.99
    except ValueError:
        return 99999.99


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


def registrar_oferta(ofertas_filtradas, nome_loja, valor_num, link_item):
    if not link_valido(link_item) or not (20 < valor_num < 5000):
        return
    if nome_loja not in ofertas_filtradas or valor_num < ofertas_filtradas[nome_loja]["valor_num"]:
        ofertas_filtradas[nome_loja] = {
            "loja": nome_loja,
            "preco_texto": formatar_reais(valor_num),
            "valor_num": round(valor_num, 2),
            "link": link_item.strip(),
        }


def buscar_precos():
    if not API_KEY:
        raise RuntimeError("A variável de ambiente SERPER_API_KEY não está definida.")

    resultados_finais = []
    headers = {
        "X-API-KEY": API_KEY,
        "Content-Type": "application/json",
    }

    for camisa in CAMISAS:
        ofertas_filtradas = {}
        imagem_escolhida = ""

        # 1. Busca principal no Google Shopping
        resp_shop = requests.post(
            "https://google.serper.dev/shopping",
            headers=headers,
            json={"q": camisa["busca"], "gl": "br", "hl": "pt-br", "num": 60},
            timeout=30,
        )
        resp_shop.raise_for_status()
        dados_shop = resp_shop.json()

        for item in dados_shop.get("shopping", []):
            titulo = item.get("title", "")
            if not titulo_valido(titulo, camisa):
                continue
            if not imagem_escolhida and item.get("imageUrl"):
                imagem_escolhida = item.get("imageUrl", "")

            loja_original = item.get("source", "")
            if any(alvo in loja_original.lower() for alvo in LOJAS_ALVO):
                nome_loja = normalizar_loja(loja_original)
                valor_num = limpar_preco(item.get("price", ""))
                registrar_oferta(ofertas_filtradas, nome_loja, valor_num, item.get("link", ""))

        # 2. Busca direcionada por loja no Serper Web para capturar preços reais de cada varejista
        for nome_exibicao, dominio in LOJAS_BUSCA:
            consulta_loja = f'{camisa["busca"]} site:{dominio}'
            try:
                resp_web = requests.post(
                    "https://google.serper.dev/search",
                    headers=headers,
                    json={"q": consulta_loja, "gl": "br", "hl": "pt-br", "num": 10},
                    timeout=25,
                )
                if resp_web.status_code != 200:
                    continue
                dados_web = resp_web.json()
                for res in dados_web.get("organic", []):
                    titulo_w = res.get("title", "")
                    snippet_w = res.get("snippet", "")
                    texto_completo = f"{titulo_w} {snippet_w}"
                    if not titulo_valido(texto_completo, camisa):
                        continue
                    valor_w = limpar_preco(texto_completo)
                    if valor_w < 99999.99:
                        registrar_oferta(ofertas_filtradas, nome_exibicao, valor_w, res.get("link", ""))
            except requests.RequestException:
                continue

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
