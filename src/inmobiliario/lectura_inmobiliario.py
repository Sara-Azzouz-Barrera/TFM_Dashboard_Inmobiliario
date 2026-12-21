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

    Ejemplos:
    1t13, 2T19, 3t2020, 4T2025.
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
    """Selecciona el lector según la extensión del archivo."""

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

    uri = os.getenv("MONGODB_URI")

    if not uri:
        raise ValueError("No se ha encontrado MONGODB_URI.")

    cliente = MongoClient(uri)

    try:

        cliente.admin.command("ping")

        db = cliente["dataSelection"]
        coleccion = db["datos_inmobiliarios"]

        # Buscar archivos Excel
        archivos_excel = sorted(
            archivo
            for archivo in CARPETA_EXCEL.iterdir()
            if archivo.suffix.lower() in [".xlsx", ".xls"]
            and not archivo.name.startswith("~$")
        )

        if not archivos_excel:
            print("No se han encontrado archivos Excel.")
            return

        # Extraer todos los registros
        registros = []

        for archivo in archivos_excel:

            datos = procesar_archivo(archivo)
            registros.extend(datos)

        if not registros:
            print("No se han extraído registros.")
            print("No se modifica la colección.")
            return

        print(
            f"\nTotal de registros extraídos: {len(registros)}"
        )

        # Eliminar posibles duplicados en los archivos
        registros_unicos = {}

        for registro in registros:

            clave = (
                registro["codigo_municipio"],
                registro["anio"],
                registro["trimestre"],
                registro["tipo_vivienda"]
            )

            registros_unicos[clave] = registro

        registros = list(registros_unicos.values())

        print(
            f"Registros únicos para cargar: {len(registros)}"
        )

        # Eliminar índices anteriores
        # Se mantiene el índice interno _id de MongoDB
        coleccion.drop_indexes()

        # Eliminar los documentos de la estructura anterior
        resultado_eliminacion = coleccion.delete_many({})

        print(
            f"Registros anteriores eliminados: "
            f"{resultado_eliminacion.deleted_count}"
        )

        # Crear el nuevo índice único compuesto
        coleccion.create_index(
            [
                ("codigo_municipio", 1),
                ("anio", 1),
                ("trimestre", 1),
                ("tipo_vivienda", 1)
            ],
            unique=True
        )

        # Preparar las operaciones de inserción
        operaciones = []

        for registro in registros:

            clave = {
                "codigo_municipio": registro["codigo_municipio"],
                "anio": registro["anio"],
                "trimestre": registro["trimestre"],
                "tipo_vivienda": registro["tipo_vivienda"]
            }

            operaciones.append(
                UpdateOne(
                    clave,
                    {"$set": registro},
                    upsert=True
                )
            )

        # Insertar los nuevos documentos
        resultado = coleccion.bulk_write(
            operaciones,
            ordered=False
        )

        print("\nProceso finalizado correctamente.")

        print(
            f"Documentos insertados: {resultado.upserted_count}"
        )

        print(
            f"Documentos modificados: {resultado.modified_count}"
        )

        print(
            f"Documentos coincidentes: {resultado.matched_count}"
        )

        print(
            f"Total de documentos en MongoDB: "
            f"{coleccion.count_documents({})}"
        )

    finally:
        cliente.close()


if __name__ == "__main__":
    main()
