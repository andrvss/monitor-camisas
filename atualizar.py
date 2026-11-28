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


def validar_preco(val):
    if val is None:
        return None
    try:
        num = round(float(val), 2)
        if PRECO_MIN <= num <= PRECO_MAX:
            return num
    except (ValueError, TypeError):
        pass
    return None


def extrair_precos_texto(texto):
    encontrados = []
    if not texto:
        return encontrados
    for m in re.finditer(r"R\$\s*([\d\.]+,\d{2})", str(texto)):
        bruto = m.group(1).replace(".", "").replace(",", ".")
        try:
            v = validar_preco(float(bruto))
            if v is not None:
                encontrados.append(v)
        except ValueError:
            continue
    return encontrados


def formatar_reais(valor_num):
    s = f"{valor_num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def extrair_dados_html(html):
    precos = []
    imagem = ""

    for bloco in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        flags=re.S | re.I,
    ):
        try:
            data = json.loads(bloco.strip())
        except Exception:
            continue

        candidatos = data if isinstance(data, list) else [data]
        for obj in candidatos:
            if not isinstance(obj, dict):
                continue
            if not imagem and obj.get("image"):
                img = obj["image"]
                if isinstance(img, list) and img and isinstance(img[0], str):
                    imagem = img[0]
                elif isinstance(img, str):
                    imagem = img

            offers = obj.get("offers")
            lista = []
            if isinstance(offers, dict):
                if isinstance(offers.get("offers"), list):
                    lista = offers["offers"]
                else:
                    lista = [offers]
            elif isinstance(offers, list):
                lista = offers

            for of in lista:
                if not isinstance(of, dict):
                    continue
                for chave in ["price", "lowPrice", "highPrice"]:
                    raw = of.get(chave)
                    if raw is not None:
                        try:
                            v = validar_preco(float(str(raw).replace(",", ".")))
                            if v is not None:
                                precos.append(v)
                        except ValueError:
                            pass

    if not precos:
        precos.extend(extrair_precos_texto(html))

    if not imagem:
        m_img = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            html,
            flags=re.I,
        )
        if m_img:
            imagem = m_img.group(1)

    return (min(precos) if precos else None), imagem


def consultar_url_exata_serper(url_alvo):
    if not SERPER_API_KEY:
        return None
    parsed = urlparse(url_alvo)
    slug = parsed.path.strip("/").split("/")[-1]
    if not slug:
        return None
    consulta = f'"{slug}" site:{parsed.netloc}'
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
        candidatos = []
        for item in dados.get("organic", []):
            texto = f"{item.get('title', '')} {item.get('snippet', '')}"
            candidatos.extend(extrair_precos_texto(texto))
        return min(candidatos) if candidatos else None
    except requests.RequestException:
        return None


def obter_preco_e_imagem(url_alvo):
    imagem_url = ""
    try:
        resp = requests.get(
            url_alvo, headers=HEADERS_BROWSER, timeout=18, allow_redirects=True
        )
        if resp.status_code == 200 and resp.text:
            preco_val, imagem_url = extrair_dados_html(resp.text)
            if preco_val is not None:
                return preco_val, imagem_url
    except requests.RequestException:
        pass

    preco_serper = consultar_url_exata_serper(url_alvo)
    return preco_serper, imagem_url


def atualizar_precos():
    with open("produtos.json", "r", encoding="utf-8") as f:
        produtos = json.load(f)

    produtos_santos = [p for p in produtos if p.get("id") == "santos-iii"] or produtos[:1]
    resultados_finais = []

    for prod in produtos_santos:
        imagem_escolhida = limpar_url(prod.get("imagem", ""))
        ofertas = []

        for entrada in prod.get("lojas", []):
            nome_loja = entrada.get("loja", "").strip()
            url_loja = limpar_url(entrada.get("url", ""))
            if not nome_loja or not url_loja:
                continue

            valor_num, img_capturada = obter_preco_e_imagem(url_loja)
            if not imagem_escolhida and img_capturada and img_capturada.startswith("http"):
                imagem_escolhida = img_capturada

            if valor_num is not None:
                ofertas.append(
                    {
                        "loja": nome_loja,
                        "preco_texto": formatar_reais(valor_num),
                        "valor_num": valor_num,
                        "link": url_loja,
                    }
                )

        ofertas.sort(key=lambda x: x["valor_num"])

        resultados_finais.append(
            {
                "id": prod.get("id", "santos-iii"),
                "nome": prod.get("nome", "Santos Camisa III"),
                "imagem": imagem_escolhida,
                "melhor_oferta": ofertas[0] if ofertas else None,
                "outras_lojas": ofertas[1:] if len(ofertas) > 1 else [],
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
