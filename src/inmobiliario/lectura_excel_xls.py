import xlrd

from normalizacion_inmobiliario import crear_registros


def detectar_columnas(hoja):
    """
    Busca la celda 'Codi'.
    Las demás columnas se identifican mediante posiciones relativas.
    """

    columna_inicio = None
    fila_encabezado = None

    for fila in range(hoja.nrows):

        for columna in range(hoja.ncols):

            valor = hoja.cell_value(fila, columna)

            if (
                isinstance(valor, str)
                and valor.strip().lower() == "codi"
            ):
                columna_inicio = columna
                fila_encabezado = fila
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

    for fila in range(fila_encabezado + 1, hoja.nrows):

        codigo = hoja.cell_value(
            fila, columnas["codigo_municipio"]
        )

        municipio = hoja.cell_value(
            fila, columnas["municipio"]
        )

        if codigo in (None, "") or municipio in (None, ""):
            continue

        datos = {
            "codigo_municipio": codigo,
            "municipio": municipio,

            "compraventas_nueva":
                hoja.cell_value(fila, columnas["compraventas_nueva"]),

            "compraventas_usada":
                hoja.cell_value(fila, columnas["compraventas_usada"]),

            "superficie_nueva":
                hoja.cell_value(fila, columnas["superficie_nueva"]),

            "superficie_usada":
                hoja.cell_value(fila, columnas["superficie_usada"]),

            "precio_total_nueva":
                hoja.cell_value(fila, columnas["precio_total_nueva"]),

            "precio_total_usada":
                hoja.cell_value(fila, columnas["precio_total_usada"]),

            "precio_m2_nueva":
                hoja.cell_value(fila, columnas["precio_m2_nueva"]),

            "precio_m2_usada":
                hoja.cell_value(fila, columnas["precio_m2_usada"]),
        }

        registros.extend(
            crear_registros(datos, anio, trimestre)
        )

    return registros


def procesar_archivo(ruta_excel, obtener_periodo):

    print(f"\nProcesando archivo: {ruta_excel.name}")

    libro = xlrd.open_workbook(str(ruta_excel))

    registros = []

    for nombre_hoja in libro.sheet_names():

        periodo = obtener_periodo(nombre_hoja)

        if periodo is None:
            continue

        anio, trimestre = periodo

        hoja = libro.sheet_by_name(nombre_hoja)

        datos = leer_hoja(
            hoja, anio, trimestre, nombre_hoja
        )

        registros.extend(datos)

        print(
            f"  Hoja {nombre_hoja}: "
            f"{len(datos)} registros extraídos"
        )

    return registros
