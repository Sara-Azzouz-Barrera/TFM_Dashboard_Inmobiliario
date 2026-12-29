import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne


# --------------------------------------------------
# 1. CONFIGURACIÓN
# --------------------------------------------------

RUTA_PROYECTO = Path(__file__).resolve().parents[3]
load_dotenv(RUTA_PROYECTO / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")

BASE_DATOS_ORIGEN = "dataSelection"
BASE_DATOS_DESTINO = "dataPreprocessed"

COLECCION = "datos_climatologicos"
TAMANO_LOTE = 1000


# --------------------------------------------------
# 2. CONVERSIÓN DE UNIDADES
# --------------------------------------------------

def convertir_unidades(registro):

    # Kelvin a grados Celsius
    if registro.get("temperatura_2m") is not None:
        registro["temperatura_2m"] -= 273.15

    if registro.get("temperatura_punto_rocio_2m") is not None:
        registro["temperatura_punto_rocio_2m"] -= 273.15

    # Metros a milímetros
    if registro.get("precipitacion_total") is not None:
        registro["precipitacion_total"] *= 1000

    # J/m² a kWh/m²
    if registro.get("radiacion_solar_descendente") is not None:
        registro["radiacion_solar_descendente"] /= 3_600_000

    # m/s a km/h
    for variable in [
        "viento_componente_u_10m",
        "viento_componente_v_10m"
    ]:
        if registro.get(variable) is not None:
            registro[variable] *= 3.6

    return registro


# --------------------------------------------------
# 3. PREPROCESAMIENTO
# --------------------------------------------------

def preprocesar_datos(coleccion_origen, coleccion_destino):

    operaciones = []
    total_leidos = 0
    total_eliminados = 0
    total_guardados = 0

    variables_climaticas = [
        "temperatura_punto_rocio_2m",
        "temperatura_2m",
        "radiacion_solar_descendente",
        "viento_componente_u_10m",
        "viento_componente_v_10m",
        "precipitacion_total"
    ]

    cursor = coleccion_origen.find({}, {"_id": 0})

    for registro in cursor:

        total_leidos += 1

        # Eliminar registros sin ninguna variable climática
        if all(
            registro.get(variable) is None
            for variable in variables_climaticas
        ):
            total_eliminados += 1
            continue

        # Convertir unidades
        registro = convertir_unidades(registro)

        # Eliminar variable altamente correlacionada
        registro.pop("temperatura_punto_rocio_2m", None)

        # Clave única: año, mes y coordenadas
        clave = {
            "anio": registro["anio"],
            "mes": registro["mes"],
            "latitud": registro["latitud"],
            "longitud": registro["longitud"]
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

            total_guardados += (
                resultado.upserted_count +
                resultado.modified_count +
                resultado.matched_count
            )

            operaciones.clear()

    # Guardar registros restantes
    if operaciones:

        resultado = coleccion_destino.bulk_write(
            operaciones,
            ordered=False
        )

        total_guardados += (
            resultado.upserted_count +
            resultado.modified_count +
            resultado.matched_count
        )

    print("\nPreprocesamiento climatológico finalizado.")
    print(f"Registros leídos: {total_leidos}")
    print(f"Registros eliminados: {total_eliminados}")
    print(f"Registros conservados: {total_leidos - total_eliminados}")
    print(f"Operaciones procesadas: {total_guardados}")
    print(f"Documentos en destino: {coleccion_destino.count_documents({})}")


# --------------------------------------------------
# 4. EJECUCIÓN PRINCIPAL
# --------------------------------------------------

def ejecutar():

    if not MONGODB_URI:
        raise ValueError("No se ha encontrado MONGODB_URI.")

    cliente = MongoClient(MONGODB_URI)

    try:
        cliente.admin.command("ping")

        coleccion_origen = cliente[
            BASE_DATOS_ORIGEN
        ][COLECCION]

        coleccion_destino = cliente[
            BASE_DATOS_DESTINO
        ][COLECCION]

        # Índice único para evitar duplicados
        coleccion_destino.create_index(
            [
                ("anio", 1),
                ("mes", 1),
                ("latitud", 1),
                ("longitud", 1)
            ],
            unique=True
        )

        print("Conexión con MongoDB establecida.")
        print("Iniciando preprocesamiento climatológico...")

        preprocesar_datos(
            coleccion_origen,
            coleccion_destino
        )

    finally:
        cliente.close()


if __name__ == "__main__":
    ejecutar()
