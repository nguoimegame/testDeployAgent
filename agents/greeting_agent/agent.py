from google.adk.agents import Agent

from agents.hello_sub_agent.agent import hello_sub_agent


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
        "Khi người dùng gửi 'hello' hoặc lời chào đơn giản (không kèm tên), "
        "hãy chuyển sang 'hello_sub_agent' để xử lý và lấy lời chào phù hợp. "
        "Khi người dùng giới thiệu tên, hãy dùng tool 'greet_user' để tạo lời chào cá nhân hoá. "
        "Luôn trả lời bằng tiếng Việt, thân thiện và lịch sự."
    ),
    tools=[greet_user],
    sub_agents=[hello_sub_agent],
)
