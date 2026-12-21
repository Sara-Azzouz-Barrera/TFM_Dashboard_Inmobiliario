from openpyxl import load_workbook
from normalizacion_inmobiliario import crear_registros


def detectar_columnas(hoja):
    """
    Busca la celda 'Codi'.
    Las demás columnas se identifican mediante posiciones relativas.
    """

    columna_inicio = None
    fila_encabezado = None

    for fila in hoja.iter_rows():

        for celda in fila:

            if (
                isinstance(celda.value, str)
                and celda.value.strip().lower() == "codi"
            ):
                columna_inicio = celda.column - 1
                fila_encabezado = celda.row - 1
                break

        if columna_inicio is not None:
            break

    if columna_inicio is None:
        return None, None

    columnas = {
        "codigo_municipio": columna_inicio,
        "municipio": columna_inicio + 1,

        "compraventas_nueva": columna_inicio + 2,
        "compraventas_usada": columna_inicio + 4,

        "superficie_nueva": columna_inicio + 7,
        "superficie_usada": columna_inicio + 9,

        "precio_total_nueva": columna_inicio + 12,
        "precio_total_usada": columna_inicio + 13,

        "precio_m2_nueva": columna_inicio + 16,
        "precio_m2_usada": columna_inicio + 17,
    }

    return columnas, fila_encabezado


def leer_hoja(hoja, anio, trimestre, nombre_hoja):

    columnas, fila_encabezado = detectar_columnas(hoja)

    if columnas is None:
        print(f"No se encontró la columna Codi en {nombre_hoja}")
        return []

    registros = []

    for fila in hoja.iter_rows(min_row=fila_encabezado + 2):

        codigo = fila[columnas["codigo_municipio"]].value
        municipio = fila[columnas["municipio"]].value

        if codigo is None or municipio is None:
            continue

        if str(municipio).strip() == "":
            continue

        datos = {
            "codigo_municipio": codigo,
            "municipio": municipio,

            "compraventas_nueva":
                fila[columnas["compraventas_nueva"]].value,

            "compraventas_usada":
                fila[columnas["compraventas_usada"]].value,

            "superficie_nueva":
                fila[columnas["superficie_nueva"]].value,

            "superficie_usada":
                fila[columnas["superficie_usada"]].value,

            "precio_total_nueva":
                fila[columnas["precio_total_nueva"]].value,

            "precio_total_usada":
                fila[columnas["precio_total_usada"]].value,

            "precio_m2_nueva":
                fila[columnas["precio_m2_nueva"]].value,

            "precio_m2_usada":
                fila[columnas["precio_m2_usada"]].value,
        }

        registros.extend(
            crear_registros(datos, anio, trimestre)
        )

    return registros


def procesar_archivo(ruta_excel, obtener_periodo):

    print(f"\nProcesando archivo: {ruta_excel.name}")

    libro = load_workbook(
        ruta_excel,
        data_only=True,
        read_only=True
    )

    registros = []

    try:

        for nombre_hoja in libro.sheetnames:

            periodo = obtener_periodo(nombre_hoja)

            if periodo is None:
                continue

            anio, trimestre = periodo
            hoja = libro[nombre_hoja]

            datos = leer_hoja(
                hoja, anio, trimestre, nombre_hoja
            )

            registros.extend(datos)

            print(
                f"  Hoja {nombre_hoja}: "
                f"{len(datos)} registros extraídos"
            )

    finally:
        libro.close()

    return registros
