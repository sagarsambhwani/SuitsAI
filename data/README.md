# Local data

Only this guide is tracked. Store inputs in regulations/ and policies/ and generated reports in runs/<run-id>/. Keep evaluation archives in the existing ignored downloads folder. These directories are outside the web deployment. Local reports contain sensitive text. Delete them when no longer needed.

From the repository root run python -m apps.worker data/regulations/input.pdf data/policies/input.pdf example-01 with the existing local environment and model installation. Open data/runs/example-01/review.json in the frontend. Choose a new run ID each time.
