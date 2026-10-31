from copy import deepcopy
import pytest


def add(attempts,results,name,role=None):
    sql='SELECT '+name+' FROM facts'
    attempts.append({'attempt_id':'a_'+name,'sql':sql,'sql_final_verifier':sql,'executed_sql':sql,'ok':True,'result_role':role})
    results.append({'result_id':'r_'+name,'attempt_id':'a_'+name,'sql':sql,'kolom':[name],
                    'baris':[{name:1}],'tool':'run_sql','tool_succeeded':True,
                    'cleanup_completed':True,'result_role':role,'request_context':{'metric':name}})
    return results[-1]


@pytest.mark.parametrize('order',[('answer','supporting'),('supporting','answer')])
def test_role_not_execution_order_selects_the_answer(order):
    from app.services.agent_results import select_current_result
    attempts=[];results=[]
    for role in order:add(attempts,results,role,role)
    assert select_current_result(attempts,results)['kolom']==['answer']


def test_multiple_unlabelled_results_require_an_explicit_selection():
    from app.services.agent_results import select_current_result,choose_result
    attempts=[];results=[]
    main=add(attempts,results,'answer');add(attempts,results,'diagnostic')
    assert select_current_result(attempts,results) is None
    choose_result(attempts,results,main['result_id'])
    assert select_current_result(attempts,results) is main


@pytest.mark.parametrize('kind',['foreign','supporting','metadata','diagnosis','failed_retry'])
def test_selection_never_promotes_foreign_supporting_or_failed_result(kind):
    from app.services.agent_results import choose_result,select_current_result
    attempts=[];results=[];main=add(attempts,results,'main')
    reference=main['result_id']
    if kind=='foreign':reference='r_from_another_request'
    elif kind=='supporting':main['result_role']='supporting'
    elif kind=='metadata':main['meta']=True
    elif kind=='diagnosis':main['tool']='diagnose_previous_result'
    elif kind=='failed_retry':attempts.append({'attempt_id':'retry','ok':False,'sql':main['sql']})
    with pytest.raises(ValueError):choose_result(attempts,results,reference)
    if kind!='foreign':assert select_current_result(attempts,results) is None


def test_single_legacy_candidate_remains_compatible_and_inputs_are_not_mutated_on_read():
    from app.services.agent_results import select_current_result
    attempts=[];results=[];main=add(attempts,results,'main')
    before=deepcopy((attempts,results))
    assert select_current_result(attempts,results) is main
    assert (attempts,results)==before
