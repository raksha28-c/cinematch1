import asyncio
from services.tmdb_service import search_movies

async def test():
    try:
        result = await search_movies("KGF")
        print("Total results:", result.get("total_results"))
        print("Movies:", result.get("results"))
    except Exception as e:
        print("Error type:", type(e).__name__)
        print("Error:", repr(e))
        print("Original cause:", repr(e.__cause__))

asyncio.run(test())
