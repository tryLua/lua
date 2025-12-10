def custom_serializer(obj):
    """JSON serializer for objects not serializable by default json code"""
    from datetime import datetime, date
    
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
        
    # Handle LangChain/Pydantic models
    if hasattr(obj, 'model_dump'):
        return obj.model_dump()
    if hasattr(obj, 'dict') and callable(obj.dict):
        return obj.dict()
    # Handle LangGraph Overwrite objects
    if type(obj).__name__ == 'Overwrite' and hasattr(obj, 'value'):
        return obj.value
    # Handle other objects with to_dict
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    # Fallback to string
    return str(obj)
