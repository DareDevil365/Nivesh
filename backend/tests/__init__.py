from services.cache_manager import cache_manager

cache_manager.disk = None  # tests must not leave made-up data for the app
