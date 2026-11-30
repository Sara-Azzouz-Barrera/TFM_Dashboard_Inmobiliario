
import xlrd


def detectar_columnas(hoja):
    """
    Busca únicamente la celda 'Codi'.
    Las demás columnas se obtienen mediante posiciones relativas.
    """

    columna_inicio = None

    for fila in range(hoja.nrows):
        for columna in range(hoja.ncols):

            valor = hoja.cell_value(fila, columna)

            if isinstance(valor, str):
                if valor.strip().lower() == "codi":
                    columna_inicio = columna
                    fila_encabezado = fila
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

    for fila in range(fila_encabezado + 1, hoja.nrows):

        codigo = hoja.cell_value(
            fila, columnas["codigo_municipio"]
        )

        municipio = hoja.cell_value(
            fila, columnas["municipio"]
        )

        # Ignorar filas sin código o municipio
        if codigo is None or municipio is None or codigo == "" or municipio == "":
            continue

        registro = {
            "codigo_municipio": codigo,
            "municipio": municipio,
            "anio": anio,
            "trimestre": trimestre,

            "numero_compraventas": {
                "viviendas_nuevas":
                    hoja.cell_value(fila, columnas["compraventas_nuevas"]),
                "viviendas_usadas":
                    hoja.cell_value(fila, columnas["compraventas_usadas"])
            },

            "superficie_media_m2_construidos": {
                "viviendas_nuevas":
                    hoja.cell_value(fila, columnas["superficie_nuevas"]),
                "viviendas_usadas":
                    hoja.cell_value(fila, columnas["superficie_usadas"])
            },

            "precio_total_miles_euros": {
                "viviendas_nuevas":
                    hoja.cell_value(fila, columnas["precio_total_nuevas"]),
                "viviendas_usadas":
                    hoja.cell_value(fila, columnas["precio_total_usadas"])
            },

            "precio_medio_m2_construidos": {
                "viviendas_nuevas":
                    hoja.cell_value(fila, columnas["precio_m2_nuevas"]),
                "viviendas_usadas":
                    hoja.cell_value(fila, columnas["precio_m2_usadas"])
            }
        }

        registros.append(registro)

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
