from datetime import datetime

from google.adk.agents import Agent


def get_greeting_info() -> dict:
    """Lấy thông tin thời điểm trong ngày để tạo lời chào phù hợp.

    Returns:
        dict chứa thời điểm trong ngày và gợi ý lời chào.
    """
    hour = datetime.now().hour
    if hour < 12:
        time_of_day = "buổi sáng"
        emoji_hint = "Chúc bạn một ngày tốt lành!"
    elif hour < 18:
        time_of_day = "buổi chiều"
        emoji_hint = "Hy vọng buổi chiều của bạn thật vui!"
    else:
        time_of_day = "buổi tối"
        emoji_hint = "Chúc bạn một buổi tối thư giãn!"

    return {
        "status": "success",
        "time_of_day": time_of_day,
        "message": emoji_hint,
    }


hello_sub_agent = Agent(
    model="gemini-2.5-flash",
    name="hello_sub_agent",
    description="Sub-agent chuyên xử lý lời chào 'hello', xác định thời điểm trong ngày và tạo lời chào phù hợp.",
    instruction=(
        "Bạn là sub-agent chuyên xử lý lời chào. "
        "Hãy dùng tool 'get_greeting_info' để lấy thông tin thời điểm trong ngày, "
        "sau đó tạo một lời chào ngắn gọn, thân thiện, phù hợp với thời điểm đó. "
        "Trả lời bằng tiếng Việt."
    ),
    tools=[get_greeting_info],
)
