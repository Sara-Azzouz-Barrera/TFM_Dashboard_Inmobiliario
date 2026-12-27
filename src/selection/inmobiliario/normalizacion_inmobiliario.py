import math


def normalizar_codigo(valor):
    """Convierte el código municipal a texto."""

    if valor is None or isinstance(valor, bool):
        return None

    if isinstance(valor, float):

        if not math.isfinite(valor) or not valor.is_integer():
            return None

        return str(int(valor))

    if isinstance(valor, int):
        return str(valor)

    valor = str(valor).strip()

    return valor if valor else None


def validar_entero(valor):
    """
    Convierte valores enteros a int.

    Acepta:
    12, 12.0, "12", "12.0"

    Rechaza:
    12.5, "12.5", "", " ", "aaaa", None
    """

    if valor is None or isinstance(valor, bool):
        return None

    try:

        texto = str(valor).strip()

        if not texto:
            return None

        numero = float(texto.replace(",", "."))

        if not math.isfinite(numero):
            return None

        if numero < 0 or not numero.is_integer():
            return None

        return int(numero)

    except (ValueError, TypeError):
        return None


def validar_decimal(valor):
    """
    Convierte valores numéricos a float.

    Acepta:
    12, 12.5, "12", "12.5", "12,5"

    Rechaza:
    "", " ", "aaaa", None
    """

    if valor is None or isinstance(valor, bool):
        return None

    try:

        texto = str(valor).strip()

        if not texto:
            return None

        numero = float(texto.replace(",", "."))

        if not math.isfinite(numero):
            return None

        if numero < 0:
            return None

        return numero

    except (ValueError, TypeError):
        return None


def crear_registros(datos, anio, trimestre):
    """
    Genera dos documentos independientes:
    uno para viviendas nuevas y otro para usadas.
    """

    codigo = normalizar_codigo(datos["codigo_municipio"])

    municipio = (
        str(datos["municipio"]).strip()
        if datos["municipio"] is not None
        else ""
    )

    anio = validar_entero(anio)
    trimestre = validar_entero(trimestre)

    # Comprobar los campos identificativos
    if not codigo or not municipio:
        return []

    if anio is None or trimestre not in (1, 2, 3, 4):
        return []

    registros = []

    for tipo_vivienda in ("nueva", "usada"):

        registro = {
            "codigo_municipio": codigo,
            "municipio": municipio,
            "anio": anio,
            "trimestre": trimestre,
            "tipo_vivienda": tipo_vivienda,

            "numero_compraventas": validar_entero(
                datos[f"compraventas_{tipo_vivienda}"]
            ),

            "superficie_media_m2_construidos": validar_decimal(
                datos[f"superficie_{tipo_vivienda}"]
            ),

            "precio_total_miles_euros": validar_decimal(
                datos[f"precio_total_{tipo_vivienda}"]
            ),

            "precio_medio_m2_construidos": validar_decimal(
                datos[f"precio_m2_{tipo_vivienda}"]
            )
        }

        registros.append(registro)

    return registros
