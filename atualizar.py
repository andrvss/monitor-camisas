import json
import os
import re
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse
import requests

SERPER_API_KEY = os.environ.get("SERPER_API_KEY")
PRECO_MIN = 110.00
PRECO_MAX = 650.00

HEADERS_BROWSER = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def limpar_url(url):
    if not url or not isinstance(url, str):
        return ""
    u = url.strip()
    if "COLE_A_URL_COMPLETA" in u:
        return ""
    if not (u.startswith("http://") or u.startswith("https://")):
        return ""
    return u


def validar_preco_valor(val):
    if val is None:
        return None
    try:
        num = round(float(val), 2)
        if PRECO_MIN <= num <= PRECO_MAX:
            return num
    except (ValueError, TypeError):
        pass
    return None


def parse_preco_texto(texto):
    if not texto:
        return None
    for m in re.finditer(r"R\$\s*([\d\.]+,\d{2})", str(texto)):
        bruto = m.group(1).replace(".", "").replace(",", ".")
        try:
            v = validar_preco_valor(float(bruto))
            if v is not None:
                return v
        except ValueError:
            continue
    return None


def formatar_reais(valor_num):
    s = f"{valor_num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def extrair_preco_e_imagem_html(html):
    preco_encontrado = None
    imagem_encontrada = ""

    # 1. JSON-LD (Schema.org Product / Offer)
    for bloco in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, flags=re.S | re.I):
        try:
            data = json.loads(bloco.strip())
        except Exception:
            continue

        candidatos = data if isinstance(data, list) else [data]
        for obj in candidatos:
            if not isinstance(obj, dict):
                continue
            if not imagem_encontrada and obj.get("image"):
                img = obj["image"]
                if isinstance(img, list) and img:
                    imagem_encontrada = img[0] if isinstance(img[0], str) else ""
                elif isinstance(img, str):
                    imagem_encontrada = img

            offers = obj.get("offers")
            lista_ofertas = []
            if isinstance(offers, dict):
                if "offers" in offers and isinstance(offers["offers"], list):
                    lista_ofertas = offers["offers"]
                else:
                    lista_ofertas = [offers]
            elif isinstance(offers, list):
                lista_ofertas = offers

            for of in lista_ofertas:
                if not isinstance(of, dict):
                    continue
                for chave in ["price", "lowPrice", "highPrice"]:
                    raw = of.get(chave)
                    if raw is not None:
                        try:
                            val = validar_preco_valor(float(str(raw).replace(",", ".")))
                            if val is not None and (preco_encontrado is None or val < preco_encontrado):
                                preco_encontrado = val
                        except ValueError:
                            pass

    # 2. Fallback em meta tags e trecho visível de R$
    if preco_encontrado is None:
        preco_encontrado = parse_preco_texto(html)

    if not imagem_encontrada:
        m_img = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, flags=re.I)
        if m_img:
            imagem_encontrada = m_img.group(1)

    return preco_encontrado, imagem_encontrada


def buscar_preco_via_serper_url(url_alvo):
    if not SERPER_API_KEY:
        return None
    parsed = urlparse(url_alvo)
    caminho = parsed.path.strip("/")
    if not caminho:
        return None
    consulta = f'site:{parsed.netloc}/{caminho.split("/")[-1]}'
    try:
        resp = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
            json={"q": consulta, "gl": "br", "hl": "pt-br", "num": 5},
            timeout=20,
        )
        if resp.status_code != 200:
            return None
        dados = resp.json()
        for item in dados.get("organic", []):
            texto = f"{item.get('title', '')} {item.get('snippet', '')}"
            val = parse_preco_texto(texto)
            if val is not None:
                return val
    except requests.RequestException:
        return None
    return None


def consultar_loja(url_alvo):
    imagem_url = ""
    try:
        resp = requests.get(url_alvo, headers=HEADERS_BROWSER, timeout=18, allow_redirects=True)
        if resp.status_code == 200 and resp.text:
            preco_val, imagem_url = extrair_preco_e_imagem_html(resp.text)
            if preco_val is not None:
                return preco_val, imagem_url
    except requests.RequestException:
        pass

    preco_fallback = buscar_preco_via_serper_url(url_alvo)
    return preco_fallback, imagem_url


def atualizar_precos():
    with open("produtos.json", "r", encoding="utf-8") as f:
        produtos = json.load(f)

    resultados_finais = []

    for prod in produtos:
        imagem_escolhida = prod.get("imagem", "") or ""
        ofertas_validas = []

        for entrada in prod.get("lojas", []):
            nome_loja = entrada.get("loja", "").strip()
            url_loja = limpar_url(entrada.get("url", ""))
            if not nome_loja or not url_loja:
                continue

            valor_num, img_capturada = consultar_loja(url_loja)
            if not imagem_escolhida and img_capturada:
                imagem_escolhida = img_capturada

            if valor_num is not None:
                ofertas_validas.append(
                    {
                        "loja": nome_loja,
                        "preco_texto": formatar_reais(valor_num),
                        "valor_num": valor_num,
                        "link": url_loja,
                    }
                )

        ofertas_validas.sort(key=lambda x: x["valor_num"])

        resultados_finais.append(
            {
                "id": prod.get("id", ""),
                "nome": prod.get("nome", ""),
                "imagem": imagem_escolhida,
                "melhor_oferta": ofertas_validas[0] if ofertas_validas else None,
                "outras_lojas": ofertas_validas[1:] if len(ofertas_validas) > 1 else [],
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
    atualizar_precos()
