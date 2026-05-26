from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime
import os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

client = MongoClient(os.environ["MONGO_URI"])
db = client["ISIS2304B04202610"]
resenas = db["resenas"]
hoteles = db["hoteles_resumen"]

def serial(doc):
    doc["_id"] = str(doc["_id"])
    return doc


@app.get("/")
def inicio():
    return {"estado": "API Dann-Alpes funcionando correctamente"}


# ============================================================
# RF1 – Crear reseña
# POST /resenas
# Body: { id_hotel, id_ciudad, id_usuario, id_reserva, calificacion, texto }
# ============================================================
@app.post("/resenas")
def crear_resena(datos: dict):
    if resenas.find_one({"id_reserva": datos["id_reserva"], "id_usuario": datos["id_usuario"]}):
        raise HTTPException(status_code=400, detail="Ya existe una reseña para esta reserva")
    doc = {
        "id_hotel":            int(datos["id_hotel"]),
        "id_ciudad":           int(datos["id_ciudad"]),
        "id_usuario":          int(datos["id_usuario"]),
        "id_reserva":          int(datos["id_reserva"]),
        "calificacion":        int(datos["calificacion"]),
        "texto":               datos["texto"],
        "fecha_creacion":      datetime.utcnow(),
        "estado":              "publicada",
        "destacada":           False,
        "votos_utiles":        [],
        "votos_utiles_count":  0
    }
    result = resenas.insert_one(doc)
    return {"mensaje": "Reseña creada", "id": str(result.inserted_id)}


# ============================================================
# RF2 – Editar reseña
# PUT /resenas/{id}
# Body: { calificacion, texto }
# ============================================================
@app.put("/resenas/{resena_id}")
def editar_resena(resena_id: str, datos: dict):
    result = resenas.update_one(
        {"_id": ObjectId(resena_id), "estado": "publicada"},
        {"$set": {
            "calificacion":       int(datos["calificacion"]),
            "texto":              datos["texto"],
            "fecha_modificacion": datetime.utcnow()
        }}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Reseña no encontrada")
    return {"mensaje": "Reseña actualizada"}


# ============================================================
# RF3 – Eliminar reseña (cliente)
# DELETE /resenas/{id}/cliente
# ============================================================
@app.delete("/resenas/{resena_id}/cliente")
def eliminar_resena_cliente(resena_id: str):
    result = resenas.update_one(
        {"_id": ObjectId(resena_id)},
        {"$set": {"estado": "eliminada_cliente"}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Reseña no encontrada")
    return {"mensaje": "Reseña eliminada"}


# ============================================================
# RF4 – Consultar reseñas de un hotel (paginadas, ordenables)
# GET /hoteles/{id_hotel}/resenas?orden=fecha|votos&pagina=1&por_pagina=10
# ============================================================
@app.get("/hoteles/{id_hotel}/resenas")
def get_resenas_hotel(id_hotel: int, orden: str = "fecha", pagina: int = 1, por_pagina: int = 10):
    sort_field = "fecha_creacion" if orden == "fecha" else "votos_utiles_count"
    skip = (pagina - 1) * por_pagina

    # Primero la destacada si existe
    destacada = resenas.find_one(
        {"id_hotel": id_hotel, "estado": "publicada", "destacada": True},
        {"_id": 0}
    )

    cursor = resenas.find(
        {"id_hotel": id_hotel, "estado": "publicada", "destacada": False},
        {"_id": 0}
    ).sort(sort_field, -1).skip(skip).limit(por_pagina)

    resultado = list(cursor)
    if destacada and pagina == 1:
        resultado = [destacada] + resultado

    return resultado


# ============================================================
# RF5 – Marcar reseña como útil
# POST /resenas/{id}/votos
# Body: { id_usuario }
# ============================================================
@app.post("/resenas/{resena_id}/votos")
def votar_resena(resena_id: str, datos: dict):
    id_usuario = int(datos["id_usuario"])
    doc = resenas.find_one({"_id": ObjectId(resena_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Reseña no encontrada")
    if id_usuario in doc.get("votos_utiles", []):
        raise HTTPException(status_code=400, detail="Ya votaste por esta reseña")
    resenas.update_one(
        {"_id": ObjectId(resena_id)},
        {
            "$push": {"votos_utiles": id_usuario},
            "$inc":  {"votos_utiles_count": 1}
        }
    )
    return {"mensaje": "Voto registrado"}


# ============================================================
# RF6 – Historial de reseñas propias
# GET /usuarios/{id_usuario}/resenas?orden=fecha|hotel
# ============================================================
@app.get("/usuarios/{id_usuario}/resenas")
def historial_resenas(id_usuario: int, orden: str = "fecha"):
    sort_field = "fecha_creacion" if orden == "fecha" else "id_hotel"
    cursor = resenas.find(
        {"id_usuario": id_usuario},
        {"_id": 0}
    ).sort(sort_field, -1)
    return list(cursor)


# ============================================================
# RF7 – Responder reseña (admin)
# POST /resenas/{id}/respuesta
# Body: { texto, id_admin }
# ============================================================
@app.post("/resenas/{resena_id}/respuesta")
def responder_resena(resena_id: str, datos: dict):
    result = resenas.update_one(
        {"_id": ObjectId(resena_id)},
        {"$set": {
            "respuesta_admin": {
                "texto":    datos["texto"],
                "fecha":    datetime.utcnow(),
                "id_admin": int(datos["id_admin"])
            }
        }}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Reseña no encontrada")
    return {"mensaje": "Respuesta guardada"}


# ============================================================
# RF8 – Eliminar reseña (admin)
# DELETE /resenas/{id}/admin
# ============================================================
@app.delete("/resenas/{resena_id}/admin")
def eliminar_resena_admin(resena_id: str):
    result = resenas.update_one(
        {"_id": ObjectId(resena_id)},
        {"$set": {"estado": "eliminada_admin"}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Reseña no encontrada")
    return {"mensaje": "Reseña eliminada por admin"}


# ============================================================
# RF9 – Destacar reseña (admin)
# PUT /resenas/{id}/destacar
# El índice uniq_destacada_por_hotel en MongoDB garantiza solo 1 por hotel
# ============================================================
@app.put("/resenas/{resena_id}/destacar")
def destacar_resena(resena_id: str):
    doc = resenas.find_one({"_id": ObjectId(resena_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Reseña no encontrada")
    # Quitar destacada anterior del mismo hotel
    resenas.update_many(
        {"id_hotel": doc["id_hotel"], "destacada": True},
        {"$set": {"destacada": False}}
    )
    resenas.update_one(
        {"_id": ObjectId(resena_id)},
        {"$set": {"destacada": True}}
    )
    return {"mensaje": "Reseña destacada"}


# ============================================================
# RFC1 – Top 10 hoteles por calificación promedio en un período
# GET /consultas/top-hoteles?fecha_ini=2024-01-01&fecha_fin=2024-12-31
# ============================================================
@app.get("/consultas/top-hoteles")
def top_hoteles(fecha_ini: str, fecha_fin: str):
    pipeline = [
        {"$match": {
            "estado": "publicada",
            "fecha_creacion": {
                "$gte": datetime.fromisoformat(fecha_ini),
                "$lte": datetime.fromisoformat(fecha_fin)
            }
        }},
        {"$group": {
            "_id": "$id_hotel",
            "promedio_calificacion": {"$avg": "$calificacion"},
            "total_resenas": {"$sum": 1}
        }},
        {"$lookup": {
            "from": "hoteles_resumen",
            "localField": "_id",
            "foreignField": "id_hotel",
            "as": "hotel_info"
        }},
        {"$unwind": "$hotel_info"},
        {"$project": {
            "_id": 0,
            "id_hotel": "$_id",
            "nombre_hotel": "$hotel_info.nombre_hotel",
            "nombre_ciudad": "$hotel_info.nombre_ciudad",
            "promedio_calificacion": {"$round": ["$promedio_calificacion", 2]},
            "total_resenas": 1
        }},
        {"$sort": {"promedio_calificacion": -1}},
        {"$limit": 10}
    ]
    return list(resenas.aggregate(pipeline))


# ============================================================
# RFC2 – Evolución de reputación de un hotel mes a mes
# GET /consultas/evolucion/{id_hotel}?anio=2024
# ============================================================
@app.get("/consultas/evolucion/{id_hotel}")
def evolucion_hotel(id_hotel: int, anio: int = 2024):
    pipeline = [
        {"$match": {
            "estado": "publicada",
            "id_hotel": id_hotel,
            "fecha_creacion": {
                "$gte": datetime(anio, 1, 1),
                "$lte": datetime(anio, 12, 31, 23, 59, 59)
            }
        }},
        {"$group": {
            "_id": {"mes": {"$month": "$fecha_creacion"}},
            "promedio_calificacion": {"$avg": "$calificacion"},
            "total_resenas": {"$sum": 1}
        }},
        {"$project": {
            "_id": 0,
            "mes": "$_id.mes",
            "promedio_calificacion": {"$round": ["$promedio_calificacion", 2]},
            "total_resenas": 1
        }},
        {"$sort": {"mes": 1}}
    ]
    return list(resenas.aggregate(pipeline))


# ============================================================
# RFC3 – Perfil comparativo de hoteles por ciudad
# GET /consultas/comparativo/{id_ciudad}
# ============================================================
@app.get("/consultas/comparativo/{id_ciudad}")
def comparativo_ciudad(id_ciudad: int):
    pipeline = [
        {"$match": {"estado": "publicada", "id_ciudad": id_ciudad}},
        {"$group": {
            "_id": "$id_hotel",
            "promedio_calificacion": {"$avg": "$calificacion"},
            "total_resenas": {"$sum": 1},
            "con_respuesta": {"$sum": {"$cond": [{"$ifNull": ["$respuesta_admin", False]}, 1, 0]}},
            "destacadas":    {"$sum": {"$cond": ["$destacada", 1, 0]}}
        }},
        {"$lookup": {
            "from": "hoteles_resumen",
            "localField": "_id",
            "foreignField": "id_hotel",
            "as": "hotel_info"
        }},
        {"$unwind": "$hotel_info"},
        {"$project": {
            "_id": 0,
            "id_hotel": "$_id",
            "nombre_hotel": "$hotel_info.nombre_hotel",
            "promedio_calificacion": {"$round": ["$promedio_calificacion", 2]},
            "total_resenas": 1,
            "pct_con_respuesta": {"$round": [{"$multiply": [{"$divide": ["$con_respuesta", "$total_resenas"]}, 100]}, 1]},
            "pct_destacadas":    {"$round": [{"$multiply": [{"$divide": ["$destacadas",    "$total_resenas"]}, 100]}, 1]}
        }},
        {"$sort": {"promedio_calificacion": -1}}
    ]
    return list(resenas.aggregate(pipeline))
