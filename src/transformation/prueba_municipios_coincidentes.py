
import os
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient


# ============================================================
# 1. CONFIGURACIÓN
# ============================================================

ROOT = Path(__file__).resolve().parents[2]

claves = [
    "municipio",
    "codigo_municipio",
    "anio",
    "trimestre"
]


# ============================================================
# 2. CONEXIÓN MONGODB
# ============================================================

load_dotenv(ROOT / ".env")

uri = os.getenv("MONGODB_URI")

if not uri:
    raise ValueError("No se ha encontrado MONGODB_URI.")

cliente = MongoClient(uri)

db = cliente["dataTransformed"]


# ============================================================
# 3. OBTENER CLAVES DE CADA COLECCIÓN
# ============================================================

def obtener_claves(nombre_coleccion):

    documentos = db[nombre_coleccion].find(
        {},
        {
            "_id": 0,
            "municipio": 1,
            "codigo_municipio": 1,
            "anio": 1,
            "trimestre": 1
        }
    )

    df = pd.DataFrame(list(documentos))

    return df.drop_duplicates(subset=claves)


# ============================================================
# 4. COMPROBAR CORRESPONDENCIA ENTRE COLECCIONES
# ============================================================

def comprobar_correspondencia():

    inmobiliario = obtener_claves("datos_inmobiliarios")
    demografico = obtener_claves("datos_demograficos")
    climatico = obtener_claves("datos_climatologicos")

    # Comparar las combinaciones inmobiliarias con las demográficas
    sin_demograficos = inmobiliario.merge(
        demografico[claves],
        on=claves,
        how="left",
        indicator=True
    )

    sin_demograficos = sin_demograficos[
        sin_demograficos["_merge"] == "left_only"
    ]

    # Comparar las combinaciones inmobiliarias con las climatológicas
    sin_climaticos = inmobiliario.merge(
        climatico[claves],
        on=claves,
        how="left",
        indicator=True
    )

    sin_climaticos = sin_climaticos[
        sin_climaticos["_merge"] == "left_only"
    ]

    # Comprobar si existen combinaciones adicionales
    demograficos_sobrantes = demografico.merge(
        inmobiliario[claves],
        on=claves,
        how="left",
        indicator=True
    )

    demograficos_sobrantes = demograficos_sobrantes[
        demograficos_sobrantes["_merge"] == "left_only"
    ]

    climaticos_sobrantes = climatico.merge(
        inmobiliario[claves],
        on=claves,
        how="left",
        indicator=True
    )

    climaticos_sobrantes = climaticos_sobrantes[
        climaticos_sobrantes["_merge"] == "left_only"
    ]

    # Resultados
    print("\n========== CORRESPONDENCIA ENTRE COLECCIONES ==========")

    print("Combinaciones inmobiliarias:", len(inmobiliario))
    print("Combinaciones demográficas:", len(demografico))
    print("Combinaciones climatológicas:", len(climatico))

    print("\nCombinaciones inmobiliarias sin correspondencia demográfica:", len(sin_demograficos))

    print("Combinaciones inmobiliarias sin correspondencia climatológica:", len(sin_climaticos))

    print("\nCombinaciones demográficas sin correspondencia inmobiliaria:", len(demograficos_sobrantes))

    print("Combinaciones climatológicas sin correspondencia inmobiliaria:", len(climaticos_sobrantes))

    # Mostrar diferencias
    if not sin_demograficos.empty:
        print("\nSin correspondencia demográfica:")
        print(sin_demograficos[claves].to_string(index=False))

    if not sin_climaticos.empty:
        print("\nSin correspondencia climatológica:")
        print(sin_climaticos[claves].to_string(index=False))

    if not demograficos_sobrantes.empty:
        print("\nRegistros demográficos adicionales:")
        print(demograficos_sobrantes[claves].to_string(index=False))

    if not climaticos_sobrantes.empty:
        print("\nRegistros climatológicos adicionales:")
        print(climaticos_sobrantes[claves].to_string(index=False))

    if (
        sin_demograficos.empty
        and sin_climaticos.empty
        and demograficos_sobrantes.empty
        and climaticos_sobrantes.empty
    ):
        print("\nCORRECTO: Las tres colecciones contienen exactamente las mismas combinaciones.")


# ============================================================
# 5. EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    try:
        cliente.admin.command("ping")
        comprobar_correspondencia()

    finally:
        cliente.close()
