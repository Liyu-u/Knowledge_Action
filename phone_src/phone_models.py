"""Compatibility layer for rule-mode schemas on Python 3.11 Android."""
import json
from pydantic import BaseModel as Model,Field,ValidationError,validator,root_validator
from pydantic.main import ModelMetaclass

ConfigDict=dict

class MobileMeta(ModelMetaclass):
    def __new__(cls,name,bases,attrs,**kwargs):
        cfg=attrs.get('model_config',{})
        if 'extra' in cfg:
            attrs['Config']=type('Config',(),{'extra':cfg['extra']})
        return super().__new__(cls,name,bases,attrs,**kwargs)

class BaseModel(Model,metaclass=MobileMeta):
    class Config:
        smart_union=True
    def model_dump(self,mode='python',**kwargs):
        return json.loads(self.json(**kwargs)) if mode=='json' else self.dict(**kwargs)
    model_copy=Model.copy
    model_dump_json=Model.json
    @classmethod
    def model_validate(cls,v):return cls.parse_obj(v)
    @classmethod
    def model_validate_json(cls,v):return cls.parse_raw(v)
    @classmethod
    def model_json_schema(cls):return cls.schema()

BaseSettings=BaseModel
field_validator=validator

def model_validator(*,mode):
    if mode!='after':raise ValueError(mode)
    def wrap(fn):
        def check(cls,values):
            return fn(cls.construct(**values)).__dict__
        check.__name__=fn.__name__
        return root_validator(skip_on_failure=True,allow_reuse=True)(check)
    return wrap

