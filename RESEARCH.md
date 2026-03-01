# Flash Navigator — Research Summary

> **Date:** 2026-03-01  
> **Sources fetched:**
>
> - https://ai.google.dev/gemini-api/docs/function-calling (updated 2026-02-26)
> - https://ai.google.dev/gemini-api/docs/image-understanding (updated 2026-02-19)
> - https://docs.cloud.google.com/run/docs/quickstarts/build-and-deploy/deploy-python-fastapi-service (updated 2026-02-25)

---

## 1. GenAI SDK — Function Calling (Python)

### SDK / Package

```
pip install google-genai
```

Import pattern:

```python
from google import genai
from google.genai import types
```

### 1a. Define a function declaration (manual JSON schema)

```python
navigate_to_url_declaration = {
    "name": "navigate_to_url",
    "description": "Navigates the browser to the specified URL.",
    "parameters": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The full URL to navigate to, e.g. 'https://example.com'",
            }
        },
        "required": ["url"],
    },
}
```

### 1b. Call generate_content with tools

```python
client = genai.Client()                       # uses GOOGLE_API_KEY env var
tools  = types.Tool(function_declarations=[navigate_to_url_declaration])
config = types.GenerateContentConfig(tools=[tools])

response = client.models.generate_content(
    model="gemini-2.5-flash",                 # or gemini-3-flash-preview
    contents="Go to google.com",
    config=config,
)
```

### 1c. Parse the function-call response

```python
if response.candidates[0].content.parts[0].function_call:
    fc = response.candidates[0].content.parts[0].function_call
    print(fc.name)    # "navigate_to_url"
    print(fc.args)    # {"url": "https://google.com"}
```

Shorthand (works for parallel calls too):

```python
for fc in response.function_calls:
    result = dispatch(fc.name, **fc.args)
```

### 1d. Return function results to the model

```python
function_response_part = types.Part.from_function_response(
    name=fc.name,
    response={"result": result},
)

# Build conversation history
contents = [
    types.Content(role="user", parts=[types.Part(text="Go to google.com")]),
    response.candidates[0].content,                     # model's turn (with function_call)
    types.Content(role="user", parts=[function_response_part]),  # function result
]

final = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=contents,
    config=config,
)
print(final.text)
```

### 1e. Automatic Function Calling (Python SDK only)

Pass real Python functions directly as tools — the SDK handles the round-trip automatically:

```python
def click_element(selector: str) -> dict:
    """Click a DOM element matching the CSS selector.

    Args:
        selector: CSS selector for the target element.

    Returns:
        A dict with status of the click action.
    """
    # ... Playwright code ...
    return {"status": "clicked", "selector": selector}

client = genai.Client()
config = types.GenerateContentConfig(tools=[click_element])

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="Click the search button",
    config=config,
)
print(response.text)  # SDK auto-dispatches click_element() and returns final text
```

**Disable** auto-calling (to handle dispatch yourself):

```python
config = types.GenerateContentConfig(
    tools=[click_element],
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
)
```

### 1f. Function Calling Modes

```python
tool_config = types.ToolConfig(
    function_calling_config=types.FunctionCallingConfig(
        mode="ANY",                     # AUTO | ANY | NONE | VALIDATED
        allowed_function_names=["navigate_to_url", "click_element"],
    )
)
config = types.GenerateContentConfig(tools=[tools], tool_config=tool_config)
```

| Mode             | Behavior                                  |
| ---------------- | ----------------------------------------- |
| `AUTO` (default) | Model decides text vs function call       |
| `ANY`            | Model **must** call a function            |
| `NONE`           | Function calling disabled                 |
| `VALIDATED`      | Like AUTO but guarantees schema adherence |

### 1g. Parallel & Compositional Calling

- **Parallel:** Model can return multiple `function_call` parts in one turn. Process them concurrently and send all results back.
- **Compositional:** Model chains calls across turns (e.g., `get_page_elements()` → `click_element()`). The Python SDK handles this automatically when `automatic_function_calling` is enabled.

### 1h. Auto Schema from Python Functions

```python
fn_decl = types.FunctionDeclaration.from_callable(callable=click_element, client=client)
print(fn_decl.to_json_dict())
```

Allowed parameter types: `int | float | bool | str | list[...] | pydantic.BaseModel`. **Avoid** `dict[str, int]`.

---

## 2. GenAI SDK — Multimodal Vision / Screenshots (Python)

### 2a. Send inline image bytes (< 20 MB total request)

```python
from google import genai
from google.genai import types

# From a local file (e.g. a Playwright screenshot)
with open("screenshot.png", "rb") as f:
    image_bytes = f.read()

client = genai.Client()
response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[
        types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
        "Describe all clickable elements on this page.",
    ],
)
print(response.text)
```

### 2b. Send image from URL

```python
import requests
from google.genai import types

image_bytes = requests.get("https://example.com/screenshot.png").content
image_part  = types.Part.from_bytes(data=image_bytes, mime_type="image/png")

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=["What is in this image?", image_part],
)
```

### 2c. Upload via File API (large / reusable files)

```python
my_file = client.files.upload(file="screenshot.png")
response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[my_file, "Analyze this screenshot."],
)
```

### 2d. Multiple images in one prompt

```python
uploaded = client.files.upload(file="page1.png")
with open("page2.png", "rb") as f:
    page2_bytes = f.read()

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[
        "What changed between these two screenshots?",
        uploaded,
        types.Part.from_bytes(data=page2_bytes, mime_type="image/png"),
    ],
)
```

### 2e. Combined: Screenshot + Function Calling (the Flash Navigator pattern)

```python
# Take screenshot with Playwright, send to Gemini with tool declarations
screenshot_bytes = await page.screenshot()

tools = types.Tool(function_declarations=[
    click_element_decl, type_text_decl, navigate_to_url_decl
])
config = types.GenerateContentConfig(tools=[tools])

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=[
        types.Part.from_bytes(data=screenshot_bytes, mime_type="image/png"),
        "User says: 'Search for flights to Tokyo'. What action should I take on this page?",
    ],
    config=config,
)
# → Model returns function_call: click_element(selector="#search-input") etc.
```

### 2f. Object Detection (bounding boxes)

Coordinates are normalized to [0, 1000] as `[ymin, xmin, ymax, xmax]`. Useful for identifying UI elements:

```python
config = types.GenerateContentConfig(response_mime_type="application/json")
response = client.models.generate_content(
    model="gemini-3-flash-preview",
    contents=[image, "Detect all buttons. Return box_2d as [ymin,xmin,ymax,xmax] normalized 0-1000."],
    config=config,
)
```

### Vision Limits

| Constraint                | Value                                                                        |
| ------------------------- | ---------------------------------------------------------------------------- |
| Max images per request    | 3,600                                                                        |
| Inline request size limit | 20 MB total                                                                  |
| Supported MIME types      | `image/png`, `image/jpeg`, `image/webp`, `image/heic`, `image/heif`          |
| Token cost                | 258 tokens if ≤384px both dims; otherwise tiled at 768×768 = 258 tokens/tile |

---

## 3. Cloud Run — Python (FastAPI) Deployment

### 3a. Simplest deploy: Source-based (no Dockerfile needed)

**Project structure:**

```
flash-navigator/
├── main.py
├── requirements.txt
```

**main.py:**

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def root():
    return {"status": "Flash Navigator running"}
```

**requirements.txt:**

```
fastapi[standard]~=0.115
google-genai~=1.0
playwright~=1.49
```

**Deploy command (Cloud Run builds the container for you):**

```bash
gcloud run deploy flash-navigator --source . --region us-central1 --allow-unauthenticated
```

Cloud Run uses Google Cloud Buildpacks to auto-detect Python and create the container. For FastAPI, it will auto-detect and use `uvicorn`.

### 3b. Custom Dockerfile (recommended for Playwright)

Since Playwright needs system-level browser binaries, you need a custom Dockerfile:

```dockerfile
FROM python:3.12-slim

# Install system deps for Playwright browsers
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget gnupg ca-certificates fonts-liberation libasound2 libatk-bridge2.0-0 \
    libatk1.0-0 libcups2 libdbus-1-3 libdrm2 libgbm1 libgtk-3-0 \
    libnspr4 libnss3 libx11-xcb1 libxcomposite1 libxdamage1 \
    libxrandr2 xdg-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install chromium --with-deps

COPY . .

# Cloud Run injects PORT env var (default 8080)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
```

**Deploy with Dockerfile:**

```bash
gcloud run deploy flash-navigator \
    --source . \
    --region us-central1 \
    --allow-unauthenticated \
    --memory 1Gi \
    --cpu 2 \
    --timeout 300
```

### 3c. Pre-requisite commands

```bash
# One-time setup
gcloud services enable run.googleapis.com cloudbuild.googleapis.com

# Grant Cloud Build service account the builder role
gcloud projects add-iam-policy-binding PROJECT_ID \
    --member=serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com \
    --role=roles/run.builder
```

### 3d. Environment variables for secrets

```bash
gcloud run deploy flash-navigator \
    --source . \
    --set-env-vars GOOGLE_API_KEY=your-key-here
# Or better, use Secret Manager:
gcloud run deploy flash-navigator \
    --source . \
    --set-secrets GOOGLE_API_KEY=google-api-key:latest
```

---

## 4. Gotchas & Version Notes

### GenAI SDK

| Item                              | Detail                                                                                                                                                                                     |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Package name**                  | `google-genai` (NOT `google-generativeai` — that's the old SDK)                                                                                                                            |
| **Recommended models**            | `gemini-2.5-flash` (stable), `gemini-2.5-pro` (stable), `gemini-3-flash-preview` (preview)                                                                                                 |
| **Automatic function calling**    | Python SDK only. TypeScript/JS must handle dispatch manually.                                                                                                                              |
| **Thought signatures (Gemini 3)** | The SDK handles them automatically. If you manually manipulate conversation history, you MUST preserve `thought_signature` on each `Part`. Do not merge parts with and without signatures. |
| **Dict params**                   | `dict[str, int]` is NOT well-supported for auto-schema. Use `pydantic.BaseModel` instead.                                                                                                  |
| **Temperature for Gemini 3**      | Keep at default `1.0`. Lowering it can cause looping/degraded performance.                                                                                                                 |
| **Function count**                | Keep active tool set to 10–20 max for best accuracy.                                                                                                                                       |
| **Token limits**                  | Function declarations count toward input token limit.                                                                                                                                      |
| **Parallel calls**                | Results can be returned in any order; matched by `tool_use_id`/`call_id`.                                                                                                                  |

### Vision / Screenshots

| Item                            | Detail                                                                                                               |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| **Inline limit**                | 20 MB total request (prompt + images). Use File API for larger.                                                      |
| **Best practice**               | Place text prompt AFTER image part in contents array.                                                                |
| **Image rotation**              | Verify images are correctly rotated before sending.                                                                  |
| **Media resolution (Gemini 3)** | New `media_resolution` param controls token-per-image allocation. Higher = better fine text reading but more tokens. |

### Cloud Run / FastAPI

| Item                      | Detail                                                                                                                    |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| **Source deploy**         | `gcloud run deploy --source .` auto-builds with Buildpacks. No Dockerfile needed for simple apps.                         |
| **Playwright caveat**     | Needs custom Dockerfile with system deps + `playwright install chromium --with-deps`.                                     |
| **PORT env var**          | Cloud Run injects `PORT` (default 8080). FastAPI/Uvicorn must bind to `0.0.0.0:$PORT`.                                    |
| **Memory for Playwright** | Allocate at least `1Gi` memory, `2` CPU for headless Chrome.                                                              |
| **Cold starts**           | Playwright + Chromium image is large (~1.5 GB). Consider `--min-instances 1` to avoid cold starts.                        |
| **Timeout**               | Default is 300s. For long automation flows, increase with `--timeout`.                                                    |
| **IAM roles needed**      | `roles/run.admin`, `roles/run.sourceDeveloper`, `roles/iam.serviceAccountUser`, `roles/run.builder` (for Cloud Build SA). |
