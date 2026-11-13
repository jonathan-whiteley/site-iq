<div align="center">

<img src="react-app/frontend/public/databricks-logo.svg" alt="Databricks" height="56">

# Site-IQ

**AI site selection for retail expansion: see where your stores win today, where the whitespace is, and which new sites the model expects to sell the most.**

[![Databricks Apps](https://img.shields.io/badge/Databricks-Apps-FF3621?logo=databricks&logoColor=white)](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/)
[![DABs](https://img.shields.io/badge/Declarative%20Automation-Bundles-FF3621?logo=databricks&logoColor=white)](https://docs.databricks.com/aws/en/dev-tools/bundles/)
[![Genie](https://img.shields.io/badge/Genie-space-0B2026)](https://docs.databricks.com/aws/en/genie/)
[![Unity Catalog](https://img.shields.io/badge/Unity%20Catalog-H3%20%2B%20ST-1B5162)](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-h3-geospatial-functions)
[![CARTO](https://img.shields.io/badge/CARTO-Marketplace-1B5162)](https://marketplace.databricks.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React + Vite](https://img.shields.io/badge/React%20%2B%20Vite-Leaflet-61DAFB?logo=react&logoColor=black)](https://vitejs.dev/)

</div>

<p align="center">
  <img src="docs/images/site-iq-hero.png" alt="Site-IQ map: FreshBowl stores and drive-time trade areas in Massachusetts with ranked expansion candidates" width="100%">
</p>

---

## ✨ What it does

| | Feature | What you get |
|---|---|---|
| 🗺️ | **Current network** | Every store with its 5 minute drive-time trade area, network KPIs, partners and competitors on one map. |
| 🎯 | **Expansion candidates** | Whitespace H3 cells scored by an XGBoost model trained on your stores, ranked by predicted annual sales and filterable by sales, population and urbanity. |
| 🧮 | **Optimizer** | Picks the best N new sites with a minimum spacing so new stores don't cannibalize each other. |
| 🤝 | **Partnership vs. new build** | Flags candidates inside a partner's trade area as co-location opportunities. |
| 💬 | **Ask in plain English** | A chat panel backed by an Agent Bricks Supervisor over the Site-IQ Genie space (optional). |

<table>
  <tr>
    <td width="50%"><img src="docs/images/site-iq-network.png" alt="Current network: FreshBowl stores and 5 minute trade areas"></td>
    <td width="50%"><img src="docs/images/site-iq-chat.png" alt="Chat panel answering a question about the top candidates"></td>
  </tr>
  <tr>
    <td align="center"><sub>Current network: 20 FreshBowl stores and their trade areas</sub></td>
    <td align="center"><sub>Chat: Supervisor over the Site-IQ Genie space</sub></td>
  </tr>
</table>

## 🏗️ How it works

```mermaid
flowchart LR
    subgraph Pipeline [Lakeflow Jobs, serverless]
        B[Bronze<br/>Census, OSM POIs,<br/>FreshBowl stores] --> S[Silver<br/>H3 features, isochrones,<br/>whitespace]
        S --> G[Gold<br/>XGBoost predictions,<br/>viz tables, Genie space]
    end
    C[(CARTO Spatial Features<br/>Marketplace)] --> B
    C --> S
    G --> UC[(Unity Catalog<br/>site_iq_gold)]
    U([Signed-in user]) -->|browser| FE[React + Leaflet<br/>react-app/frontend]
    FE -->|/api| BE[FastAPI<br/>react-app/main.py]
    BE -->|app service principal| W[SQL warehouse]
    W --> UC
    BE -->|optional| A[Agent Bricks Supervisor] --> GS[Genie space]
    FE -->|tiles + key| T[CARTO basemaps]
```

- **The app reads as its service principal.** Grant it `SELECT` on the three Site-IQ schemas once (see [Privileges](#privileges)); users don't need their own grants.
- **The model trains on your store network.** By default that's the synthetic FreshBowl network the bronze job generates; point `stores_table` at a real table to use real stores.
- **The basemap is the only thing that leaves Databricks from the browser:** Leaflet loads CARTO tiles with your key.

## 🚀 Quick start

> [!NOTE]
> **You need three things from outside the repo before the first deploy:**
> 1. The **CARTO Spatial Features: USA (H3 Resolution 8)** listing installed from Databricks Marketplace (catalog `carto_spatial_features_usa_h3_res_8`).
> 2. A **CARTO basemap API key** (free, see [CARTO setup](#-carto-setup)).
> 3. A **US Census API key** (free at [api.census.gov/data/key_signup.html](https://api.census.gov/data/key_signup.html)).
>
> Plus a Pro or Serverless SQL warehouse and Databricks CLI 0.250 or newer.

1. **Clone** the repo.

   ```bash
   git clone https://github.com/jonathan-whiteley/site-iq.git && cd site-iq
   ```

2. **Store the keys** in a secret scope named `site_iq`. Copy each key to your clipboard, then run its line (the key never shows in your shell history).

   ```bash
   databricks secrets create-scope site_iq --profile <profile>
   databricks secrets put-secret site_iq carto_basemap_key --string-value "$(pbpaste)" --profile <profile>
   databricks secrets put-secret site_iq census_api_key --string-value "$(pbpaste)" --profile <profile>
   ```

   No CARTO key yet? Store the value `none`: the app runs with a plain background until you add one.

3. **Deploy** the bundle to your workspace and catalog.

   ```bash
   databricks bundle deploy -t prod --profile <profile> --var catalog=<catalog>
   ```

4. **Run the pipeline** (bronze, silver, gold; about two hours, mostly drive-time isochrones).

   ```bash
   databricks bundle run site_selection_pipeline -t prod --profile <profile> --var catalog=<catalog>
   ```

5. **Grant the app's service principal** read access. Get its id with `databricks apps get site-iq --profile <profile>` (`service_principal_client_id`), then run in a SQL editor:

   ```sql
   GRANT USE CATALOG ON CATALOG <catalog> TO `<sp-id>`;
   GRANT USE SCHEMA, SELECT ON SCHEMA <catalog>.site_iq_bronze TO `<sp-id>`;
   GRANT USE SCHEMA, SELECT ON SCHEMA <catalog>.site_iq_silver TO `<sp-id>`;
   GRANT USE SCHEMA, SELECT ON SCHEMA <catalog>.site_iq_gold TO `<sp-id>`;
   ```

6. **Start the app** and open the URL it prints.

   ```bash
   databricks bundle run site_iq -t prod --profile <profile> --var catalog=<catalog>
   ```

After a code change, run step 3 then step 6 again. Pass the same `--var` values to `deploy`, `run` and `destroy`; `bundle destroy` does not remove the grants or the secret scope.

> [!WARNING]
> **The app name is `site-iq`.** If your workspace already has an app with that name, deploying adopts or collides with it. Change `name` in `resources/app.yml` first, and know that changing it later recreates the app (new service principal, new URL, grants to redo).

> [!NOTE]
> **The built UI is committed** (`react-app/frontend/dist`) because the app serves it as static files. After frontend changes, run `npm run build` in `react-app/frontend` and commit `dist/`.

## 🗺️ CARTO setup

CARTO basemaps now require an API key. Without one, tiles render as **"API KEY REQUIRED"**.

| | |
|---|---|
| **Get a key** | Free at [carto.com/basemaps/apikey](https://carto.com/basemaps/apikey). No account needed; it arrives by email in about a minute. |
| **Free tier** | Commercial use is free up to 1M tile requests a month (non-commercial up to 5M). |
| **Old keys** | Keys registered before 2026-09-23 stop working after 2026-11-30. Re-key if your tiles go blank. |
| **Where it lives** | Secret `site_iq/carto_basemap_key`, bound to the app as the `carto-basemap-key` resource and read as `CARTO_BASEMAP_KEY`. |
| **Visibility** | The key is sent in the browser's tile requests. That's normal for basemap keys, so don't reuse a key you care about. |
| **Attribution** | The map keeps "© OpenStreetMap contributors, © CARTO", which CARTO requires. |

To change the key: update the secret, then `databricks bundle run site_iq` to restart the app.

The **Marketplace dataset** is separate from the basemap key. The pipeline reads `carto_spatial_features_usa_h3_res_8.carto.derived_spatialfeatures_usa_h3res8_v1_yearly_v4`; if CARTO publishes a new version, set `carto_table`.

## 🔧 Deploy to your own workspace, catalog and schema

> [!IMPORTANT]
> **Everything workspace-specific is a bundle variable in `databricks.yml`.** Override with `--var name=value`, or add your own target. The `dev` target is the reference demo (`jdub_demo`).

| Setting | What to set | Default |
|---|---|---|
| `catalog` | Catalog for the Site-IQ schemas | `main` |
| `bronze_schema` / `silver_schema` / `gold_schema` | Schema names | `site_iq_bronze` / `site_iq_silver` / `site_iq_gold` |
| `warehouse_id` | Pro or Serverless warehouse for the app and the Genie space | lookup: `Serverless Starter Warehouse` |
| `carto_table` | CARTO H3 res 8 features table | `carto_spatial_features_usa_h3_res_8.carto.derived_spatialfeatures_usa_h3res8_v1_yearly_v4` |
| `stores_table` | Your stores table (`location_id, store_name, latitude, longitude, address, city, state, zip_code`, optional `annual_sales`) | empty: synthetic FreshBowl |
| `census_api_key` | Census key, if you'd rather not use the secret | empty: reads `site_iq/census_api_key` |
| `store_count` | FreshBowl stores across `state_filter` | `400` |
| `expansion_state_stores` | FreshBowl stores in the expansion state | `20` |
| `seed` | Seed for the synthetic network | `42` |
| `state_filter` | States for H3 features and stores | `MA,MI,VA,NY,WA,MD,NJ` |
| `expansion_state` | State to find new sites in (must be in `state_filter`) | `MA` |
| `state_fips` | Census FIPS code matching `expansion_state` | `25` |
| `valhalla_url` | Valhalla routing API for drive times | `https://valhalla1.openstreetmap.de` |
| `agent_endpoint` | Supervisor serving endpoint for chat | `none` (chat shows setup steps) |
| `user_email` | Job failure notifications | empty |
| `acs_year` | ACS 5-year survey end year | `2023` |

### Chat agent (optional)

1. **Run the pipeline once.** The gold job creates the Genie space `Site-IQ FreshBowl Expansion Analytics - <catalog>`.
2. **Create an Agent Bricks Supervisor** with that Genie space as its only agent, and note its serving endpoint.
3. **Wire it in:** give the app's service principal `CAN_RUN` on the Genie space (Genie space, Share), set `agent_endpoint`, and add the endpoint to the app's resources in your target so the service principal can query it:

   ```yaml
   targets:
     prod:
       variables:
         agent_endpoint: <endpoint>
       resources:
         apps:
           site_iq:
             resources:
               - name: agent-endpoint
                 serving_endpoint:
                   name: <endpoint>
                   permission: CAN_QUERY
   ```

4. **Redeploy** (Quick start steps 3 and 6).

### Privileges

| Who | Needs | Why |
|---|---|---|
| **You** (the person deploying) | `USE CATALOG` + `CREATE SCHEMA` on `<catalog>` | The bundle creates the three schemas and a volume |
| **You** | `USE CATALOG` + `SELECT` on `carto_spatial_features_usa_h3_res_8` | The jobs run as you and read the CARTO share |
| **You** | `CAN_USE` on the warehouse; secret scope `site_iq` | Genie space creation; storing keys |
| **The app's service principal** (created with the app) | `USE CATALOG`, `USE SCHEMA` + `SELECT` on the three schemas | Quick start step 5 |
| **The app's service principal** | `CAN_USE` on the warehouse, `READ` on the secret, `CAN_QUERY` on the Supervisor | Granted by the bundle's app resources |
| **The app's service principal** | `CAN_RUN` on the Site-IQ Genie space | The Supervisor queries Genie as the app (chat agent step 3) |

> [!TIP]
> **Can't create schemas in your catalog?** Ask the catalog owner to create `site_iq_bronze`, `site_iq_silver` and `site_iq_gold` and grant you `ALL PRIVILEGES` on them. Full list in `docs/PERMISSIONS.md`.

## 🧪 Local development

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                                     # generator and app config tests

cd react-app
DATABRICKS_CONFIG_PROFILE=<profile> DATABRICKS_WAREHOUSE_ID=<id> DATABRICKS_CATALOG=<catalog> \
  uvicorn main:app --reload --port 8000

cd frontend && npm install && npm run dev      # http://localhost:5173
```

Local runs query as your CLI profile, not the app's service principal.

## 📁 Project structure

```
.
├── databricks.yml              👈 bundle variables and targets: the file to edit
├── resources/
│   ├── app.yml                 the site-iq app: env, warehouse, CARTO key secret
│   ├── bronze_job.yml          Census, OSM POIs, FreshBowl stores
│   ├── silver_job.yml          H3 features, isochrones, whitespace
│   ├── gold_job.yml            predictions, viz tables, Genie space
│   └── orchestration_job.yml   site_selection_pipeline: bronze, silver, gold
├── transformations/
│   ├── lib/freshbowl.py        synthetic store network (unit tested)
│   ├── 01_bronze/ 02_silver/ 03_gold/
├── react-app/
│   ├── main.py  api/  core/  services/  models/   FastAPI backend
│   └── frontend/               React + Leaflet UI (dist/ committed)
├── tests/                      pytest
└── docs/
    ├── PERMISSIONS.md
    └── images/                 README screenshots
```

## 🩺 Troubleshooting

| Symptom | Fix |
|---|---|
| Map tiles say **API KEY REQUIRED** | The CARTO key is missing, invalid or an old pre-2026-09-23 key. Update `site_iq/carto_basemap_key`, then `databricks bundle run site_iq`. |
| **Basemap off: add a CARTO basemap key** notice | The secret holds `none` or is blank. Same fix as above. |
| **TABLE_OR_VIEW_NOT_FOUND** on `carto_spatial_features_usa_h3_res_8...` | Install the Marketplace listing, or CARTO published a new version: list tables in the `carto` schema and set `carto_table`. |
| **State XX: placed only N of M stores** | Too many stores for the spacing in a small state. Lower `store_count` or `expansion_state_stores`. |
| **expansion_state ... must be in state_filter** | Add the expansion state to `state_filter`. |
| **Chat isn't connected yet** | Set up the [chat agent](#chat-agent-optional). |
| App loads but the map is empty | The pipeline hasn't finished, or the service principal is missing the step 5 grants. |
| Deploy fails on the **carto-basemap-key** resource | The secret must exist before deploy. Create it (value `none` is fine). |

## 🗂️ About the data

**Everything about the stores is synthetic.** FreshBowl is a made-up fast-casual brand: the bronze job places 400 stores in proportion to population, gives them seeded annual sales driven by local demographics and food and drink activity, and scatters synthetic customer pins around the Massachusetts stores. No real store, sales or device data is in this repo or produced by it.

Real, public inputs: CARTO Spatial Features (population, demographics and POI counts per H3 cell, via Databricks Marketplace), US Census ACS and TIGER boundaries, Census Gazetteer place names, OpenStreetMap POIs, and Valhalla drive times.

Originally built by [Samyuktha Thumala](https://github.com/samyuktha-thumala/geospatial-retail-site-selection); Site-IQ packaging, FreshBowl network and app by Jonathan Whiteley.

---

<p align="center">Made with ❤️ by Jonathan Whiteley at Databricks</p>
