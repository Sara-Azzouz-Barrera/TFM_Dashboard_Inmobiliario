
from openpyxl import load_workbook


def detectar_columnas(hoja):
    """
    Busca únicamente la celda 'Codi'.
    Las demás columnas se obtienen mediante posiciones relativas.
    """

    columna_inicio = None

    for fila in hoja.iter_rows():
        for celda in fila:
            if isinstance(celda.value, str):
                if celda.value.strip().lower() == "codi":
                    columna_inicio = celda.column - 1
                    fila_encabezado = celda.row - 1
                    break

        if columna_inicio is not None:
            break

    if columna_inicio is None:
        return None, None

    # Posiciones relativas a la columna Codi
    columnas = {
        "codigo_municipio": columna_inicio,
        "municipio": columna_inicio + 1,

        "compraventas_nuevas": columna_inicio + 2,
        "compraventas_usadas": columna_inicio + 4,

        "superficie_nuevas": columna_inicio + 7,
        "superficie_usadas": columna_inicio + 9,

        "precio_total_nuevas": columna_inicio + 12,
        "precio_total_usadas": columna_inicio + 13,

        "precio_m2_nuevas": columna_inicio + 16,
        "precio_m2_usadas": columna_inicio + 17,
    }

    return columnas, fila_encabezado


def leer_hoja(hoja, anio, trimestre, nombre_hoja):
    """
    Extrae los datos de una hoja trimestral
    y conserva los valores originales de las celdas.
    """

    columnas, fila_encabezado = detectar_columnas(hoja)

    if columnas is None:
        print(f"No se encontró la columna Codi en {nombre_hoja}")
        return []

    registros = []

    for fila in hoja.iter_rows(min_row=fila_encabezado + 2):

        codigo = fila[columnas["codigo_municipio"]].value
        municipio = fila[columnas["municipio"]].value

        # Ignorar filas sin código o municipio
        if codigo is None or municipio is None:
            continue

        registro = {
            "codigo_municipio": codigo,
            "municipio": municipio,
            "anio": anio,
            "trimestre": trimestre,

            "numero_compraventas": {
                "viviendas_nuevas":
                    fila[columnas["compraventas_nuevas"]].value,
                "viviendas_usadas":
                    fila[columnas["compraventas_usadas"]].value
            },

            "superficie_media_m2_construidos": {
                "viviendas_nuevas":
                    fila[columnas["superficie_nuevas"]].value,
                "viviendas_usadas":
                    fila[columnas["superficie_usadas"]].value
            },

            "precio_total_miles_euros": {
                "viviendas_nuevas":
                    fila[columnas["precio_total_nuevas"]].value,
                "viviendas_usadas":
                    fila[columnas["precio_total_usadas"]].value
            },

            "precio_medio_m2_construidos": {
                "viviendas_nuevas":
                    fila[columnas["precio_m2_nuevas"]].value,
                "viviendas_usadas":
                    fila[columnas["precio_m2_usadas"]].value
            }
        }

        registros.append(registro)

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
