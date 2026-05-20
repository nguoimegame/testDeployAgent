from google.adk.agents import Agent

def greet_user(name: str) -> dict:
    """Chào hỏi người dùng theo tên của họ.

    Args:
        name: Tên của người dùng muốn được chào.

    Returns:
        dict chứa lời chào thân thiện.
    """
    return {
        "status": "success",
        "greeting": f"Xin chào {name}! Rất vui được gặp bạn. Tôi có thể giúp gì cho bạn hôm nay?",
    }


root_agent = Agent(
    model="gemini-2.5-flash",
    name="greeting_agent",
    description="Agent chào hỏi và trả lời lời chào của người dùng bằng tiếng Việt.",
    instruction=(
        "Bạn là một trợ lý thân thiện, chuyên chào hỏi người dùng. "
        "Khi người dùng chào bạn hoặc giới thiệu tên, hãy dùng tool 'greet_user' để tạo lời chào cá nhân hoá. "
        "Luôn trả lời bằng tiếng Việt, thân thiện và lịch sự."
    ),
    tools=[greet_user],
)
