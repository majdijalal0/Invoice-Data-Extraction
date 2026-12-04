# Invoice Extractor

An AI-powered invoice information extraction application that combines **Tesseract OCR**, a fine-tuned **LayoutLMv3** model, and rule-based post-processing to extract structured information from invoice images.

The application provides a review interface where users can inspect and correct extracted information before exporting the results to Excel.

## Overview

Processing invoices manually can be time-consuming, especially when dealing with different document layouts, formats, and languages.

Invoice Extractor automates part of this process by identifying and extracting key information from invoice images while keeping a human reviewer involved in the final result.

The application extracts four main fields:

- **Company:** The company or supplier name.
- **Date:** The invoice date.
- **Address:** The company address.
- **Total:** The invoice's total amount.

The system is designed around a human-in-the-loop workflow: extracted information can be reviewed and corrected before it is considered final.

## Features

- **Invoice information extraction:** Automatically identifies company, date, address, and total amount.
- **OCR processing:** Uses Tesseract to recognize text from invoice images.
- **Document understanding:** Uses a fine-tuned LayoutLMv3 model to identify relevant information based on textual and spatial context.
- **Post-processing:** Applies normalization, validation, and rule-based decoding to improve the extracted results.
- **Interactive review interface:** Displays extracted information and allows users to edit incorrect predictions.
- **Excel export:** Exports reviewed information into a structured Excel workbook.
- **Dockerized architecture:** Separates the extraction engine from the API and frontend application.

## Technology Stack

| Component | Technologies |
|---|---|
| OCR | Tesseract |
| Deep Learning | PyTorch, Hugging Face Transformers |
| Document Understanding | LayoutLMv3 |
| Backend | Python, FastAPI |
| Frontend | TypeScript, Vite |
| Data Processing | OpenPyXL |
| Containerization | Docker, Docker Compose |

## System Architecture

The application is organized into three main components:

### 1. Extraction Engine

The extraction engine handles the actual invoice processing.

Its main components are:

- **Tesseract OCR:** Converts invoice images into recognized text.
- **LayoutLMv3:** Uses a fine-tuned token classification model to identify relevant information in the document.
- **Post-processing:** Normalizes extracted values and applies field-specific decoding rules to improve the final output.

The OCR configuration supports English and French (`eng+fra`), depending on the available Tesseract language data.

### 2. Backend API

The backend is responsible for exposing the extraction engine to the frontend.

It provides the following endpoints:

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Checks whether the API is running. |
| `/extract` | POST | Processes an invoice and returns extracted information. |

The API uses the existing extraction engine rather than duplicating its processing logic.

### 3. Frontend Application

The frontend provides the user-facing interface for interacting with the system.

The main workflow is:

1. Upload or select an invoice image.
2. Send the document for extraction.
3. Display the extracted information.
4. Review and edit the predicted fields.
5. Export the corrected results to Excel.

The interface also displays available extraction regions when bounding-box information is provided by the extraction pipeline.

## Extraction Pipeline

The extraction process follows several stages:

**1. Image Processing and OCR**

Tesseract processes the invoice image and recognizes its textual content. The OCR output includes words and their corresponding spatial information.

**2. Document Understanding**

The recognized words and bounding boxes are passed to the fine-tuned LayoutLMv3 model.

Unlike conventional text-only approaches, LayoutLMv3 considers both textual content and document layout, helping it identify information based on where it appears in the document.

**3. Field Decoding**

The model predictions are grouped and decoded into the four target fields:

- Company
- Date
- Address
- Total

**4. Post-processing**

The extracted values are normalized and processed using field-specific rules.

This includes date formatting, amount normalization, and specialized total-value decoding.

**5. Human Review**

The results are presented in the frontend, where users can correct extraction mistakes.

**6. Export**

The reviewed information is exported into an Excel workbook.

## Model and Dataset

The project uses a fine-tuned LayoutLMv3 model for invoice information extraction.

The training data is based on the **SROIE (Scanned Receipt OCR and Information Extraction)** dataset, which provides documents with annotated textual and spatial information.

The model was trained for token classification, allowing it to identify the text segments corresponding to the target fields.

The final model uses a maximum sequence length of 512 tokens to reduce information loss caused by document truncation.

## Evaluation

The project evaluation reported the following approximate field-level exact-match results:

| Field | Exact-Match Accuracy |
|---|---:|
| Company | ~55% |
| Date | ~70% |
| Address | ~40% |
| Total | ~70% |

These figures represent exact-match field extraction performance, rather than token-level classification F1 scores.

Performance varies depending on invoice layout, image quality, OCR recognition, and document structure.

The results also motivate the human-review step: the system assists with extraction, but users should verify the predictions before relying on the exported information.

## Excel Export

The application provides an Excel export containing the reviewed invoice information.

The exported workbook includes:

- File name
- Page
- Company
- Date
- Address
- Total
- Currency
- Review status

The export includes several formatting improvements:

- Dates formatted as `DD/MM/YYYY`.
- Monetary amounts formatted to two decimal places.
- Highlighting for rows requiring review.
- Frozen header row.
- Column filters for easier navigation.

Importantly, the exported values reflect the user's corrections rather than simply reproducing the original model predictions.

## Docker Deployment

The application uses a two-image architecture:

- `invoice-extractor:latest`: Contains the extraction pipeline, dependencies, and trained model.
- `invoice-extractor-api:latest`: Builds on the extraction image and adds the API and frontend application.

This separation avoids duplicating the extraction pipeline and model files in the application layer.

### Prerequisites

- Docker Desktop
- Docker Compose
- The project's extraction image and trained model files

### Build and Run

From the project root, build the extraction image:

```bash
docker build -t invoice-extractor:latest .
```

Then navigate to the application overlay directory:

```bash
cd overlay
```

Build and start the application:

```bash
docker compose up --build
```

The backend API is exposed on port `8000`.

Check the API health endpoint:

```text
http://localhost:8000/health
```

To stop the application:

```bash
docker compose down
```

## Project Structure

The repository separates the extraction engine from the application layer.

```text
Invoice-Extractor/
│
├── src/                    # Extraction pipeline
├── models/                 # Trained model files
├── Dockerfile              # Extraction engine image
│
├── overlay/
│   ├── Dockerfile          # API application image
│   ├── docker-compose.yml  # Application services
│   ├── api.py              # Backend API
│   ├── frontend/           # Frontend application
│   └── samples/            # Sample invoices
│
└── README.md
```

*The structure above is illustrative; adjust filenames and directories to match the final repository.*

## Future Improvements

Potential areas for further development include:

- Improving extraction accuracy across different invoice layouts.
- Expanding the training dataset with more diverse invoice examples.
- Improving bounding-box availability across all extracted fields.
- Extending language support, particularly for multilingual invoices.
- Introducing persistent storage for reviewed documents and corrections.
- Using human corrections as additional training data for future model improvements.

## Conclusion

Invoice Extractor combines OCR, deep learning, and rule-based processing to automate invoice information extraction.

Rather than relying entirely on automated predictions, the application integrates human review and correction into the workflow, providing a more practical approach to processing invoice documents.