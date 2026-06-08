from agent import orchestrator
from agent.orchestrator import talk_with_model



while True:
    input_question = input("User: ")
    if input_question.lower() == 'exit' or input_question.lower() == 'quit':
        break
    talk_with_model(input_question)