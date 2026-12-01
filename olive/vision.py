import base64


class VisionService:
    def __init__(self, settings):
        self.settings = settings
        self.client = None
        if settings.has_openai:
            from openai import OpenAI
            kwargs = {"api_key": settings.openai_api_key}
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            self.client = OpenAI(**kwargs)

    def describe(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
        if not self.client:
            return "Uploaded image received. Configure OPENAI_API_KEY to enable visual garment analysis."
        encoded = base64.b64encode(image_bytes).decode("utf-8")
        response = self.client.responses.create(
            model=self.settings.openai_chat_model,
            instructions="Describe only visible clothing, accessories, colors, fabrics, fit, and style. Do not identify people or infer sensitive traits.",
            input=[{"role": "user", "content": [
                {"type": "input_text", "text": "Extract concise fashion search descriptors from this image."},
                {"type": "input_image", "image_url": f"data:{mime_type};base64,{encoded}"},
            ]}],
        )
        return response.output_text
