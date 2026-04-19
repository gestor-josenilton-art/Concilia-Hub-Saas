FROM python:3.14-slim
WORKDIR /app
COPY . /app
EXPOSE 8000
CMD ["python", "app.py"]
