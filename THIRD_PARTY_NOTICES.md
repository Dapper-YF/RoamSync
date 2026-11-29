# Third-party notices

RoamSync uses open-source packages through its Python, TypeScript, and Android
dependency lock files. Their respective licenses remain with their authors.

## Product references (not incorporated)

- TREK (AGPL-3.0): interaction and information-architecture research only. No
  TREK source code, styles, images, icons, or branding are included.
- Wanderlog, Google Maps, and TripIt: public product behavior was reviewed; no
  proprietary source code or assets are included.
- MapLibre and Organic Maps: public map-layer concepts were reviewed; neither
  project is currently bundled as a runtime dependency.
- FloatTrip (MIT), Tripper (Apache-2.0), TravelPlanner (MIT), and LangGraph:
  public Agent architecture and evaluation patterns were reviewed. No source
  code, prompts, datasets, or assets from these projects are incorporated by
  this change. Any future code adoption requires a pinned commit and a separate
  attribution review.

This file must be updated when a new dependency requiring attribution is added.

## Runtime Agent dependencies

- LangGraph (MIT) is used to model the resumable planning state machine.
- LangGraph Checkpoint PostgreSQL (MIT) stores durable graph checkpoints in the
  existing RoamSync PostgreSQL database.
- OpenAI Python SDK (Apache-2.0) provides the typed client used against the
  configured Responses API endpoint, including DeepSeek's compatible endpoint.

## Explore city index

The Chinese city suggestions in `web/src/nearby/cities.json` use the V6
prototype’s normalized city index. City names and coordinates draw from
[GeoNames](https://www.geonames.org/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Administrative names and subdivisions draw from [modood/china-division](https://github.com/modood/china-division)
under the WTFPL. The index supplies city candidates and approximate city centers.
Live place results and GCJ-02 maps use the existing AMap integration.
