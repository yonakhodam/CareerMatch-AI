"""Explicit fixed-weight renormalized component removals and component-only variants."""
from .hybrid_matching import validate_weights,COMPONENTS
def ablation_weights(weights):
 w=validate_weights(weights);result=[]
 for key in COMPONENTS:
  drop={k:(0. if k==key else v) for k,v in w.items()};result.append({'name':'without_'+key,'weights':validate_weights(drop) if sum(drop.values()) else None,'already_zero':w[key]==0,'status':'no_effect_selected_weight_zero' if w[key]==0 else 'no_active_component_remains' if not sum(drop.values()) else 'fixed_weight_renormalized'})
 return result
