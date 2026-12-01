FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The catalogue is intentionally copied into the image. The MVP never fetches
# its seed data from GitHub or another remote URL at startup.
COPY app.py .
COPY olive ./olive
COPY pages ./pages
COPY data/FashionBrandsBerlin-RevenueBase.csv ./data/FashionBrandsBerlin-RevenueBase.csv
COPY .env.example ./.env.example
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
