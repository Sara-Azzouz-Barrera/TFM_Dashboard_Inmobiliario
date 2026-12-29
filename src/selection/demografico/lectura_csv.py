
import os
import pandas as pd

from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError


# ---------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------

RUTA_PROYECTO = Path(__file__).resolve().parents[3]

RUTA_CSV = (
    RUTA_PROYECTO
    / "data"
    / "raw"
    / "demografico"
    / "data.csv"
)

ANIO_INICIO = 2013
ANIO_FIN = 2026

TAMANO_LOTE = 1000

NOMBRE_BASE_DATOS = "dataSelection"
NOMBRE_COLECCION = "datos_demograficos"


# ---------------------------------------------------------
# CONEXIÓN A MONGODB
# ---------------------------------------------------------

load_dotenv(RUTA_PROYECTO / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")

if not MONGODB_URI:
    raise ValueError("No se ha encontrado MONGODB_URI en el archivo .env")


def conectar_mongodb():

    cliente = MongoClient(MONGODB_URI)

    cliente.admin.command("ping")

    base_datos = cliente[NOMBRE_BASE_DATOS]
    coleccion = base_datos[NOMBRE_COLECCION]

    # Índice único por año y municipio
    coleccion.create_index(
        [("anio", 1), ("municipio", 1)],
        unique=True
    )

    print("Conexión a MongoDB establecida correctamente.")

    return cliente, coleccion


# ---------------------------------------------------------
# LECTURA Y PREPROCESAMIENTO DEL CSV
# ---------------------------------------------------------

def leer_csv():

    if not RUTA_CSV.exists():
        raise FileNotFoundError(
            f"No se ha encontrado el archivo: {RUTA_CSV}"
        )

    print("Leyendo archivo CSV...")

    df = pd.read_csv(
        RUTA_CSV,
        sep=",",
        encoding="utf-8-sig",
        dtype={
            "municipi": "string",
            "sexe": "string",
            "concepte": "string"
        }
    )

    # Comprobar que existen las columnas necesarias
    columnas_necesarias = [
        "any",
        "municipi",
        "sexe",
        "concepte",
        "valor"
    ]

    columnas_faltantes = [
        columna for columna in columnas_necesarias
        if columna not in df.columns
    ]

    if columnas_faltantes:
        raise ValueError(
            f"Faltan columnas en el CSV: {columnas_faltantes}"
        )

    # Normalizar campos de texto
    df["sexe"] = df["sexe"].str.strip().str.lower()
    df["concepte"] = df["concepte"].str.strip().str.lower()
    df["municipi"] = df["municipi"].str.strip()

    # Convertir el año a formato numérico
    df["any"] = pd.to_numeric(
        df["any"],
        errors="coerce"
    )

    # Seleccionar únicamente población total
    df = df[
        (df["sexe"] == "total") &
        (df["concepte"] == "població")
    ]

    # Seleccionar el periodo 2013-2026
    df = df[
        (df["any"] >= ANIO_INICIO) &
        (df["any"] <= ANIO_FIN)
    ]

    # Conservar únicamente los campos necesarios
    df = df[
        ["any", "municipi", "valor"]
    ].copy()

    # Renombrar columnas
    df.rename(
        columns={
            "any": "anio",
            "municipi": "municipio",
            "valor": "poblacion_total"
        },
        inplace=True
    )

    # Convertir población a formato numérico
    df["poblacion_total"] = pd.to_numeric(
        df["poblacion_total"],
        errors="coerce"
    )

    # Comprobar valores nulos
    if df.isnull().any().any():
        raise ValueError(
            "Se han encontrado valores nulos en los datos seleccionados."
        )

    # Convertir año y población a enteros
    if (
        (df["poblacion_total"] < 0).any() or
        (df["poblacion_total"] % 1 != 0).any()
    ):
        raise ValueError(
            "Se han encontrado valores de población no válidos."
        )

    df["anio"] = df["anio"].astype(int)
    df["poblacion_total"] = df["poblacion_total"].astype(int)

    # Comprobar duplicados por año y municipio
    if df.duplicated(
        subset=["anio", "municipio"]
    ).any():
        raise ValueError(
            "Se han encontrado registros duplicados por año y municipio."
        )

    print(f"Registros preparados: {len(df)}")

    return df


# ---------------------------------------------------------
# CARGA DE DATOS EN MONGODB
# ---------------------------------------------------------

def cargar_datos(df, coleccion):

    operaciones = []
    total_procesados = 0

    print("Iniciando carga de datos demográficos...")

    for _, registro in df.iterrows():

        documento = {
            "anio": int(registro["anio"]),
            "municipio": str(registro["municipio"]),
            "poblacion_total": int(registro["poblacion_total"])
        }

        # Clave de identificación del registro
        clave = {
            "anio": documento["anio"],
            "municipio": documento["municipio"]
        }

        operacion = UpdateOne(
            clave,
            {"$set": documento},
            upsert=True
        )

        operaciones.append(operacion)

        # Ejecutar operaciones por lotes
        if len(operaciones) >= TAMANO_LOTE:

            resultado = coleccion.bulk_write(
                operaciones,
                ordered=False
            )

            total_procesados += (
                resultado.upserted_count +
                resultado.modified_count
            )

            operaciones = []

            print(
                f"Registros procesados: {total_procesados}"
            )

    # Procesar el último lote
    if operaciones:

        resultado = coleccion.bulk_write(
            operaciones,
            ordered=False
        )

        total_procesados += (
            resultado.upserted_count +
            resultado.modified_count
        )

    print("Carga de datos finalizada.")
    print(f"Registros insertados o actualizados: {total_procesados}")


# ---------------------------------------------------------
# EJECUCIÓN PRINCIPAL
# ---------------------------------------------------------

def ejecutar():

    cliente = None

    try:

        df = leer_csv()

        cliente, coleccion = conectar_mongodb()

        cargar_datos(df, coleccion)

    except Exception as error:

        print(f"Error durante la ejecución: {error}")

    finally:

        if cliente is not None:
            cliente.close()
            print("Conexión a MongoDB cerrada.")


if __name__ == "__main__":
    ejecutar()
