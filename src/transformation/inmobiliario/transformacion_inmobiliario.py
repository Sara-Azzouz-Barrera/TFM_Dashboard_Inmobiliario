import os
from pathlib import Path

import geopandas as gpd
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne


# ============================================================
# 1. CONFIGURACIÓN
# ============================================================

ROOT = Path(__file__).resolve().parents[3]

RUTA_GEOGRAFICA = (
    ROOT / "data" / "raw" / "geografico" /
    "divisions-administratives-v2r2-20260120.gpkg"
)

CAPA_GEOGRAFICA = "_61_municipis-5000"

TAMANO_LOTE = 1000


# ============================================================
# 2. CONEXIÓN MONGODB
# ============================================================

load_dotenv(ROOT / ".env")

uri = os.getenv("MONGODB_URI")

if not uri:
    raise ValueError("No se ha encontrado MONGODB_URI.")

cliente = MongoClient(uri)

db_preprocessed = cliente["dataPreprocessed"]
db_transformed = cliente["dataTransformed"]

coleccion_origen = db_preprocessed["datos_inmobiliarios"]
coleccion_destino = db_transformed["datos_inmobiliarios"]


# ============================================================
# 3. RENOMBRAR VARIABLES Y CARGAR MUNICIPIOS
# ============================================================

RENOMBRAR_VARIABLES = {
    "precio_medio_m2_construidos": "precio_medio_m2",
    "precio_total_miles_euros": "precio_total_medio",
    "superficie_media_m2_construidos": "superficie_media"
}


def cargar_municipios():

    municipios = gpd.read_file(
        RUTA_GEOGRAFICA,
        layer=CAPA_GEOGRAFICA
    )

    municipios["codigo_municipio"] = (
        municipios["CODIMUNI"].astype(str).str[:5]
    )

    municipios = municipios[
        ["codigo_municipio", "NOMMUNI"]
    ].drop_duplicates("codigo_municipio")

    return dict(
        zip(
            municipios["codigo_municipio"],
            municipios["NOMMUNI"]
        )
    )


# ============================================================
# 4. TRANSFORMAR DATOS INMOBILIARIOS
# ============================================================

def transformar_datos():

    print("\nTransformando datos inmobiliarios...")

    mapa_municipios = cargar_municipios()

    cursor = coleccion_origen.find({}, {"_id": 0})

    total_origen = coleccion_origen.count_documents({})

    operaciones = []

    total_insertados = 0
    total_actualizados = 0
    total_coincidentes = 0
    total_procesados = 0

    print("Registros de origen:", total_origen)

    for registro in cursor:

        # Renombrar variables
        for nombre_original, nombre_nuevo in RENOMBRAR_VARIABLES.items():

            if nombre_original in registro:
                registro[nombre_nuevo] = registro.pop(nombre_original)

        # Asignar el nombre municipal del fichero ICGC
        codigo = str(registro["codigo_municipio"]).zfill(5)

        if codigo in mapa_municipios:
            registro["municipio"] = mapa_municipios[codigo]
        else:
            raise ValueError(
                f"No se ha encontrado el municipio con código {codigo}"
            )

        # Identificar cada registro
        clave = {
            "codigo_municipio": registro["codigo_municipio"],
            "tipo_vivienda": registro["tipo_vivienda"],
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

        # Guardar por lotes
        if len(operaciones) >= TAMANO_LOTE:

            resultado = coleccion_destino.bulk_write(
                operaciones,
                ordered=False
            )

            total_insertados += resultado.upserted_count
            total_actualizados += resultado.modified_count
            total_coincidentes += resultado.matched_count

            total_procesados += len(operaciones)

            print(
                f"Procesados: {total_procesados}/{total_origen}"
            )

            operaciones.clear()

    # Guardar los registros restantes
    if operaciones:

        resultado = coleccion_destino.bulk_write(
            operaciones,
            ordered=False
        )

        total_insertados += resultado.upserted_count
        total_actualizados += resultado.modified_count
        total_coincidentes += resultado.matched_count

        total_procesados += len(operaciones)

        print(
            f"Procesados: {total_procesados}/{total_origen}"
        )

    print("\n========== ALMACENAMIENTO ==========")
    print("Base de datos: dataTransformed")
    print("Colección: datos_inmobiliarios")

    print("Registros procesados:", total_procesados)
    print("Documentos insertados:", total_insertados)
    print("Documentos modificados:", total_actualizados)
    print("Documentos coincidentes:", total_coincidentes)

    print("Total de documentos en MongoDB:", coleccion_destino.count_documents({}))


# ============================================================
# 5. EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    try:
        cliente.admin.command("ping")
        transformar_datos()

    finally:
        cliente.close()