import requests
import os
import json

from ai_agent._utils.env import load_env


load_env()

API_KEY = os.getenv("GEMINI_API_KEY")

# Gemini 기반 분석 함수는 현재 비활성화되어 있습니다.
# 필요시 아래 코드를 참고하여 활성화하세요.
#
# def analyze_project(payload):
#     prompt = f"""
# 다음 데이터를 기반으로 프로젝트 감사 보고서를 작성하라.
# {json.dumps(payload, ensure_ascii=False)}
# """
#     res = requests.post(
#         "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent",
#         params={"key": API_KEY},
#         json={
#             "contents": [{"parts": [{"text": prompt}]}]
#         }
#     )
#     return res.json()["candidates"][0]["content"]["parts"][0]["text"]
