from tavily import TavilyClient
import json
import chainlit as cl
from openai import OpenAI
from config import Config
from prompts import query_writer_instructions, summarizer_instructions, reflection_instructions

client = OpenAI(base_url=Config.AI_API_URL, api_key=Config.AI_API_KEY)

def llm(developer_prompt, user_prompt, temperature=0, response_format={"type": "json_object"}):
    params = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": developer_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": temperature
    }
    if response_format:
        params["response_format"] = response_format

    response = client.chat.completions.create(**params)
    return response.choices[0].message.content


def optimize_search_query(research_topic):
    formatted_instructions = query_writer_instructions.format(research_topic=research_topic)
    result = llm(formatted_instructions, "genera una query ottimizzata per la ricerca web:")
    try:
        obj = json.loads(result)
    except json.JSONDecodeError:
        raise ValueError(f"Output non valido: {result}")
    return obj

def _format_content(result):
    return f"""
Fonte {result['title']}:\n===\n
URL: {result['url']}\n===\n
Estratto: {result['content']}\n===\n
    """

def web_research(search_query):
    tavily_api_key= Config.TAVILY_API_KEY
    max_results = 10
    include_raw= False
    
    client = TavilyClient(api_key=tavily_api_key)
    response = client.search(
        query=search_query,
        max_results=max_results,
        include_raw=include_raw
    )
    results = response.get("results", [])
    titles = [result["title"] for result in results]
    contents = [_format_content(result) for result in results]
    
    return {
        "sources_gathered": titles, 
        "contents_gathered": contents
        }

def summarize_sources(web_research_results, research_topic, running_summary=None):
    
    current_results = "\n".join(web_research_results)
    
    if running_summary:
        message = (
            f"Estendi questo riassunto {running_summary}\n\n"
            f"con questi nuovi risultati {current_results} \n"
            f"sul tema: {research_topic}"
        )
    else:
        message = (
            f"Estendi questo riassunto {current_results} "
            f"sul tema: {research_topic}"
        )

    output_formatter = None
    return llm(summarizer_instructions, message, 0.2, output_formatter)

def reflect_on_summary(research_topic, running_summary):
    result = llm(
        reflection_instructions.format(research_topic=research_topic),
        f"Identifica una lacuna e genera  una domanda per la prossima ricerca basandoti su: {running_summary}"
        )
    return json.loads(result)


#FASE 1



@cl.on_message
async def main(message: cl.Message):
    user_message = message.content
    osq = optimize_search_query(user_message)
    
    # feedback utente
    query, aspect, reason = osq["query"], osq["aspect"], osq["reason"]


    await cl.Message(
        author="system", 
        content=f"Query di ricerca ottimizzata:\n: {query}.\n Mi sono soffermato su questo aspetto:\n {aspect}.\n Ho scelto questa formulazione perchè:\n {reason}",
    ).send()
    
    
    
    # FASE 2
    
    
    running_summary = None
    max_cycles = 4
    

   
    while True:
    
    
        results = web_research(query)
        
        titles = "\n".join(results['sources_gathered'])
        
        await cl.Message(
            author="system", 
            content=f"Fonti trovate:\n {titles}").send()
        
        
        summary = summarize_sources(results['contents_gathered'], query, running_summary)
        running_summary = summary
        
        
        await cl.Message(
            author="system",
            content=f"Riassunto attuale:\n {summary}"
        ).send()
        
        
        max_cycles -= 1
        if max_cycles <= 0:
            break
        
        
        
        ros = reflect_on_summary(query, summary)
        query = ros.get('domanda di approfondimento', f"Dimmmi di più su {query}")
        lacuna_conoscenza = ros.get('lacuna_conoscenza', "")
        
        await cl.Message(
            author="system",
            content=f"Prossima ricerca:\n {query}.\n Mi sono soffermato su questo perchè: \n {lacuna_conoscenza}").send()


# FASE 3

    await cl.Message(
        author="assistant",
        content=f"Ricerca completata. Riassunto finale:\n {running_summary}"
    ).send()