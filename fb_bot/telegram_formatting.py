def build_plain_text_payload(chat_id, text):
    """Builds a Telegram payload that treats message text as plain text."""
    return {
        "chat_id": chat_id,
        "text": text,
    }
