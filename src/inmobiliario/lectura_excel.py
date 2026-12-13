
import re
import os

from pathlib import Path
from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv

import lectura_excel_xlsx
import lectura_excel_xls

# Rutas del proyecto
CARPETA_EXCEL = Path("data/raw/inmobiliario")


def obtener_periodo(nombre_hoja):
    """
    Obtiene el año y el trimestre del nombre de la hoja.
    Ejemplos: 1t13, 2T19, 3t2020, 4T2025.
    """

    coincidencia = re.fullmatch(
        r"([1-4])[tT](\d{2}|\d{4})",
        nombre_hoja.strip()
    )

    if not coincidencia:
        return None

    trimestre = int(coincidencia.group(1))
    anio = int(coincidencia.group(2))

    if anio < 100:
        anio += 2000

    return anio, trimestre


def procesar_archivo(ruta_excel):
    """
    Selecciona el lector según la extensión del archivo.
    """

    extension = ruta_excel.suffix.lower()

    if extension == ".xlsx":
        return lectura_excel_xlsx.procesar_archivo(
            ruta_excel, obtener_periodo
        )

    elif extension == ".xls":
        return lectura_excel_xls.procesar_archivo(
            ruta_excel, obtener_periodo
        )

    else:
        print(f"Formato no compatible: {ruta_excel.name}")
        return []


def main():

    load_dotenv()

    cliente = MongoClient(os.getenv("MONGODB_URI"))

    try:
        cliente.admin.command("ping")

        db = cliente["dataSelection"]
        coleccion = db["datos_inmobiliarios"]

        # Crear índice único compuesto
        coleccion.create_index(
            [
                ("codigo_municipio", 1),
                ("anio", 1),
                ("trimestre", 1)
            ],
            unique=True
        )

        # Buscar archivos XLS y XLSX
        archivos_excel = sorted(
            archivo
            for archivo in CARPETA_EXCEL.iterdir()
            if archivo.suffix.lower() in [".xlsx", ".xls"]
            and not archivo.name.startswith("~$")
        )

        if not archivos_excel:
            print("No se han encontrado archivos Excel.")
            return

        operaciones = []

        for archivo in archivos_excel:

            registros = procesar_archivo(archivo)

            for registro in registros:

                clave = {
                    "codigo_municipio": registro["codigo_municipio"],
                    "anio": registro["anio"],
                    "trimestre": registro["trimestre"]
                }

                operaciones.append(
                    UpdateOne(
                        clave,
                        {"$set": registro},
                        upsert=True
                    )
                )

        if operaciones:

            resultado = coleccion.bulk_write(
                operaciones,
                ordered=False
            )

            print("\nProceso finalizado.")
            print(f"Registros insertados: {resultado.upserted_count}")
            print(f"Registros modificados: {resultado.modified_count}")
            print(f"Registros coincidentes: {resultado.matched_count}")

    finally:
        cliente.close()


if __name__ == "__main__":
    main()
