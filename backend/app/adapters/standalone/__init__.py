"""Standalone adapters: public services called over HTTP with httpx.

At Sane migration these become Sane Connections (the routing key, mail) and
plain config (the NWS/Nominatim URLs). The fire and evacuation feeds already
run on Sane's maps plugin (``adapters/sane``).
"""
