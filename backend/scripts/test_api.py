"""测试DashScope API响应格式"""
import dashscope
from dashscope import Generation

dashscope.api_key = 'sk-2d97e31b3c1a449f92b262c6861f8a74'

print("测试DashScope Generation API...")
response = Generation.call(
    model='qwen-turbo',
    prompt='你好',
    temperature=0.7,
    max_tokens=100
)

print(f"Status Code: {response.status_code}")
print(f"Response Type: {type(response)}")
print(f"Has output: {hasattr(response, 'output')}")

if hasattr(response, 'output'):
    print(f"Output Type: {type(response.output)}")
    print(f"Output Attributes: {[a for a in dir(response.output) if not a.startswith('_')]}")
    
    if hasattr(response.output, 'text'):
        print(f"Output.text: {response.output.text}")
    else:
        print("Output.text: Not found")
    
    if hasattr(response.output, 'choices'):
        print(f"Output.choices: {response.output.choices}")
        if response.output.choices and len(response.output.choices) > 0:
            choice = response.output.choices[0]
            print(f"Choice Type: {type(choice)}")
            print(f"Choice Attributes: {[a for a in dir(choice) if not a.startswith('_')]}")
            if hasattr(choice, 'message'):
                print(f"Choice.message: {choice.message}")
                if hasattr(choice.message, 'content'):
                    print(f"Choice.message.content: {choice.message.content}")
else:
    print("No output attribute found")

print(f"Full response: {response}")
