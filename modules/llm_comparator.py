"""
LLM Comparator - Send JSON and TOON to Ollama and compare responses
"""

import json
import requests
from typing import Dict, Any, List
from loguru import logger
import time


class OllamaComparator:
    """Compare LLM responses using JSON vs TOON as context."""

    def __init__(self, model: str = "llama3.2:1b", ollama_url: str = "http://localhost:11434"):
        self.model = model
        self.ollama_url = ollama_url
        self.api_endpoint = f"{ollama_url}/api/generate"

    def query_with_json(self, json_data: Dict[str, Any], question: str) -> Dict[str, Any]:
        """
        Send question to Ollama with JSON as context.

        Args:
            json_data: The JSON document
            question: Question to ask about the data

        Returns:
            Response from LLM including timing and token stats
        """
        logger.info(f"📤 Querying Ollama with JSON context: {question}")

        # Prepare prompt with JSON
        json_str = json.dumps(json_data, indent=2)
        prompt = f"""You are given the following JSON document:

```json
{json_str}
```

Question: {question}

Please answer based on the JSON data above."""

        return self._send_to_ollama(prompt, "json")

    def query_with_toon(self, toon_schema: str, question: str) -> Dict[str, Any]:
        """
        Send question to Ollama with TOON schema as context.

        Args:
            toon_schema: The TOON schema
            question: Question to ask about the data

        Returns:
            Response from LLM including timing and token stats
        """
        logger.info(f"📤 Querying Ollama with TOON context: {question}")

        # Prepare prompt with TOON
        prompt = f"""You are given the following TOON schema definition:

```
{toon_schema}
```

Question: {question}

Please answer based on the TOON schema above."""

        return self._send_to_ollama(prompt, "toon")

    def _send_to_ollama(self, prompt: str, context_type: str) -> Dict[str, Any]:
        """Send prompt to Ollama and get response."""
        start_time = time.time()

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False
        }

        try:
            response = requests.post(self.api_endpoint, json=payload, timeout=120)
            response.raise_for_status()
            result = response.json()

            elapsed = time.time() - start_time

            return {
                "context_type": context_type,
                "model": self.model,
                "response": result.get("response", ""),
                "total_duration_ms": result.get("total_duration", 0) / 1_000_000,  # Convert ns to ms
                "load_duration_ms": result.get("load_duration", 0) / 1_000_000,
                "prompt_eval_count": result.get("prompt_eval_count", 0),
                "prompt_eval_duration_ms": result.get("prompt_eval_duration", 0) / 1_000_000,
                "eval_count": result.get("eval_count", 0),
                "eval_duration_ms": result.get("eval_duration", 0) / 1_000_000,
                "elapsed_seconds": elapsed,
                "prompt_size_chars": len(prompt),
                "response_size_chars": len(result.get("response", ""))
            }

        except requests.RequestException as e:
            logger.error(f"Failed to query Ollama: {e}")
            raise

    def compare_responses(
        self,
        json_data: Dict[str, Any],
        toon_schema: str,
        questions: List[str]
    ) -> Dict[str, Any]:
        """
        Compare LLM responses for JSON vs TOON across multiple questions.

        Args:
            json_data: Original JSON document
            toon_schema: TOON schema
            questions: List of questions to ask

        Returns:
            Comparison results
        """
        logger.info(f"🔬 Starting LLM comparison with {len(questions)} questions")

        comparison_results = {
            "model": self.model,
            "questions_tested": len(questions),
            "results": [],
            "summary": {
                "json_total_time_ms": 0,
                "toon_total_time_ms": 0,
                "json_total_tokens": 0,
                "toon_total_tokens": 0
            }
        }

        for i, question in enumerate(questions, 1):
            logger.info(f"Question {i}/{len(questions)}: {question}")

            # Query with JSON
            json_response = self.query_with_json(json_data, question)
            logger.success(f"✅ JSON response received ({json_response['elapsed_seconds']:.2f}s)")

            # Query with TOON
            toon_response = self.query_with_toon(toon_schema, question)
            logger.success(f"✅ TOON response received ({toon_response['elapsed_seconds']:.2f}s)")

            # Compare
            question_result = {
                "question": question,
                "json_response": {
                    "answer": json_response["response"],
                    "time_ms": json_response["total_duration_ms"],
                    "tokens_used": json_response["eval_count"],
                    "prompt_tokens": json_response["prompt_eval_count"],
                    "prompt_size": json_response["prompt_size_chars"]
                },
                "toon_response": {
                    "answer": toon_response["response"],
                    "time_ms": toon_response["total_duration_ms"],
                    "tokens_used": toon_response["eval_count"],
                    "prompt_tokens": toon_response["prompt_eval_count"],
                    "prompt_size": toon_response["prompt_size_chars"]
                },
                "comparison": {
                    "time_difference_ms": json_response["total_duration_ms"] - toon_response["total_duration_ms"],
                    "time_reduction_percent": round((1 - toon_response["total_duration_ms"] / max(json_response["total_duration_ms"], 1)) * 100, 2),
                    "prompt_size_reduction_percent": round((1 - toon_response["prompt_size_chars"] / max(json_response["prompt_size_chars"], 1)) * 100, 2),
                    "token_reduction_percent": round((1 - toon_response.get("prompt_eval_count", 0) / max(json_response.get("prompt_eval_count", 1), 1)) * 100, 2)
                }
            }

            comparison_results["results"].append(question_result)

            # Update summary
            comparison_results["summary"]["json_total_time_ms"] += json_response["total_duration_ms"]
            comparison_results["summary"]["toon_total_time_ms"] += toon_response["total_duration_ms"]
            comparison_results["summary"]["json_total_tokens"] += json_response["prompt_eval_count"]
            comparison_results["summary"]["toon_total_tokens"] += toon_response["prompt_eval_count"]

        # Calculate summary stats
        summary = comparison_results["summary"]
        summary["average_time_reduction_percent"] = round(
            (1 - summary["toon_total_time_ms"] / max(summary["json_total_time_ms"], 1)) * 100, 2
        )
        summary["average_token_reduction_percent"] = round(
            (1 - summary["toon_total_tokens"] / max(summary["json_total_tokens"], 1)) * 100, 2
        )

        self._print_comparison_report(comparison_results)

        return comparison_results

    def _print_comparison_report(self, results: Dict[str, Any]):
        """Print detailed comparison report."""
        print("\n" + "="*80)
        print("🤖 OLLAMA LLM COMPARISON: JSON vs TOON")
        print("="*80)
        print(f"Model: {results['model']}")
        print(f"Questions tested: {results['questions_tested']}\n")

        for i, result in enumerate(results["results"], 1):
            print(f"\n{'─'*80}")
            print(f"QUESTION {i}: {result['question']}")
            print(f"{'─'*80}")

            print(f"\n📊 JSON Response:")
            print(f"  Answer: {result['json_response']['answer'][:200]}...")
            print(f"  Time: {result['json_response']['time_ms']:.0f}ms")
            print(f"  Prompt tokens: {result['json_response']['prompt_tokens']}")
            print(f"  Prompt size: {result['json_response']['prompt_size']} chars")

            print(f"\n📊 TOON Response:")
            print(f"  Answer: {result['toon_response']['answer'][:200]}...")
            print(f"  Time: {result['toon_response']['time_ms']:.0f}ms")
            print(f"  Prompt tokens: {result['toon_response']['prompt_tokens']}")
            print(f"  Prompt size: {result['toon_response']['prompt_size']} chars")

            comp = result["comparison"]
            print(f"\n⚡ Efficiency Gains:")
            print(f"  ⏱️  Time saved: {abs(comp['time_difference_ms']):.0f}ms ({comp['time_reduction_percent']:+.1f}%)")
            print(f"  💾 Prompt size reduction: {comp['prompt_size_reduction_percent']:.1f}%")
            print(f"  🎯 Token reduction: {comp['token_reduction_percent']:.1f}%")

        print(f"\n{'='*80}")
        print("📈 OVERALL SUMMARY")
        print(f"{'='*80}")
        summary = results["summary"]
        print(f"Total JSON time: {summary['json_total_time_ms']:.0f}ms")
        print(f"Total TOON time: {summary['toon_total_time_ms']:.0f}ms")
        print(f"Average time reduction: {summary['average_time_reduction_percent']:.1f}%")
        print(f"\nTotal JSON tokens: {summary['json_total_tokens']}")
        print(f"Total TOON tokens: {summary['toon_total_tokens']}")
        print(f"Average token reduction: {summary['average_token_reduction_percent']:.1f}%")
        print(f"{'='*80}\n")

    def test_ollama_connection(self) -> bool:
        """Test if Ollama is running and model is available."""
        try:
            response = requests.get(f"{self.ollama_url}/api/tags", timeout=5)
            response.raise_for_status()

            models = response.json().get("models", [])
            model_names = [m.get("name") for m in models]

            if self.model in model_names:
                logger.success(f"✅ Ollama connected! Model '{self.model}' is available")
                return True
            else:
                logger.warning(f"⚠️  Model '{self.model}' not found. Available: {model_names}")
                return False

        except Exception as e:
            logger.error(f"❌ Cannot connect to Ollama at {self.ollama_url}: {e}")
            logger.info("Make sure Ollama is running: ollama serve")
            return False
