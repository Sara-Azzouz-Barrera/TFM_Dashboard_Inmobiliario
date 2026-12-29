import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne


# ---------------------------------------------------------
# 1. CONFIGURACIÓN
# ---------------------------------------------------------

RUTA_PROYECTO = Path(__file__).resolve().parents[3]

load_dotenv(RUTA_PROYECTO / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")

BASE_DATOS_ORIGEN = "dataSelection"
BASE_DATOS_DESTINO = "dataPreprocessed"

COLECCION = "datos_demograficos"

TAMANO_LOTE = 1000


# ---------------------------------------------------------
# 2. CONEXIÓN A MONGODB
# ---------------------------------------------------------

def conectar_mongodb():

    if not MONGODB_URI:
        raise ValueError(
            "No se ha encontrado MONGODB_URI en el archivo .env"
        )

    cliente = MongoClient(MONGODB_URI)

    cliente.admin.command("ping")

    coleccion_origen = cliente[
        BASE_DATOS_ORIGEN
    ][COLECCION]

    coleccion_destino = cliente[
        BASE_DATOS_DESTINO
    ][COLECCION]

    # Evitar duplicados por año y municipio
    coleccion_destino.create_index(
        [("anio", 1), ("municipio", 1)],
        unique=True
    )

    print("Conexión a MongoDB establecida correctamente.")

    return cliente, coleccion_origen, coleccion_destino


# ---------------------------------------------------------
# 3. PREPROCESAMIENTO DE LOS DATOS
# ---------------------------------------------------------

def preprocesar_datos(coleccion_origen, coleccion_destino):

    operaciones = []

    total_leidos = 0
    total_eliminados = 0

    cursor = coleccion_origen.find({})

    print("Iniciando preprocesamiento demográfico...")

    for registro in cursor:

        total_leidos += 1

        # Eliminar registros correspondientes a Catalunya
        if registro["municipio"].strip().casefold() == "catalunya":
            total_eliminados += 1
            continue

        # Conservar el resto de registros
        documento = {
            "anio": registro["anio"],
            "municipio": registro["municipio"],
            "poblacion_total": registro["poblacion_total"]
        }

        # Clave única: año y municipio
        clave = {
            "anio": documento["anio"],
            "municipio": documento["municipio"]
        }

        operaciones.append(
            UpdateOne(
                clave,
                {"$set": documento},
                upsert=True
            )
        )

        # Guardar por lotes
        if len(operaciones) >= TAMANO_LOTE:

            coleccion_destino.bulk_write(
                operaciones,
                ordered=False
            )

            operaciones.clear()

    # Guardar registros restantes
    if operaciones:

        coleccion_destino.bulk_write(
            operaciones,
            ordered=False
        )

    print("\nPreprocesamiento demográfico finalizado.")
    print(f"Registros leídos: {total_leidos}")
    print(f"Registros eliminados: {total_eliminados}")
    print(f"Registros conservados: {total_leidos - total_eliminados}")
    print("Documentos en destino:", coleccion_destino.count_documents({}))


# ---------------------------------------------------------
# 4. EJECUCIÓN PRINCIPAL
# ---------------------------------------------------------

def ejecutar():

    cliente = None

    try:

        cliente, coleccion_origen, coleccion_destino = conectar_mongodb()

        preprocesar_datos(
            coleccion_origen,
            coleccion_destino
        )

    except Exception as error:

        print(f"Error durante el preprocesamiento: {error}")

    finally:

        if cliente is not None:
            cliente.close()
            print("Conexión a MongoDB cerrada.")


if __name__ == "__main__":
    ejecutar()
