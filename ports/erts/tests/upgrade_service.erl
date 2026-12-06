%% SPDX-License-Identifier: Apache-2.0
-module(upgrade_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2,reference/0]).

start(normal,[]) -> gen_server:start_link(?MODULE,[],[]).
stop(_) -> ok.

init([]) ->
    Deadline = erlang:monotonic_time(millisecond)+5000,
    Schedulers = erlang:system_info(schedulers_online),
    true = Schedulers =:= 1 orelse Schedulers =:= 2,
    false = erlang:module_loaded(upgrade_target),
    {module,upgrade_target} = code:load_binary(upgrade_target,path(1),upgrade_versions:code(1)),
    1 = upgrade_target:value(),
    false = erlang:check_old_code(upgrade_target),
    Table = ets:new(upgrade_literals,[private,set]),
    retain_literal(Table,1),
    %% Invalid bytes must fail before publication, preserving current code.
    {error,[{upgrade_target,badfile}]} = code:atomic_load([{upgrade_target,path(2),<<1,2,3>>}]),
    1 = upgrade_target:value(),
    false = erlang:check_old_code(upgrade_target),
    Parent = self(),
    Workers = [{N,spawn_opt(fun() ->
        Lane = 1+(N rem Schedulers),
        Lane = erlang:system_info(scheduler_id),
        mark_normal(Lane,N,Schedulers),
        upgrade_target:start(Parent,100*N,Deadline)
    end,[monitor,{scheduler,1+(N rem Schedulers)}])} || N <- lists:seq(1,4)],
    lists:foreach(fun({_N,{Pid,_}}) ->
        receive {upgrade_entered,Pid,1} -> ok
        after remaining(Deadline) -> error(upgrade_entry_timeout) end
    end,Workers),
    check_workers(Workers,1,0,Deadline),
    replace(Workers,Table,1,2,Deadline),
    replace(Workers,Table,2,3,Deadline),
    lists:foreach(fun({N,{Pid,Monitor}}) ->
        Ref = make_ref(),Pid ! {stop,self(),Ref},
        receive {upgrade_stopped,Ref,Pid} -> ok
        after remaining(Deadline) -> error(upgrade_stop_timeout) end,
        receive {'DOWN',Monitor,process,Pid,normal} -> ok
        after remaining(Deadline) -> error(upgrade_exit_timeout) end,
        erlang:display({upgrade_cleanup,N,Pid})
    end,Workers),
    true = code:delete(upgrade_target),
    true = erlang:check_old_code(upgrade_target),
    true = code:soft_purge(upgrade_target),
    false = erlang:check_old_code(upgrade_target),
    false = erlang:module_loaded(upgrade_target),
    false = erlang:function_exported(upgrade_target,value,0),
    false = code:is_loaded(upgrade_target),
    check_literals(Table),
    true = erlang:monotonic_time(millisecond) =< Deadline,
    io:format("upgrade_service ready generations=3 workers=4 migrations=8 refused=2 purged=3 schedulers=~B~n",
              [Schedulers]),
    {ok,#{literals=>Table}}.

replace(Workers,Table,Old,New,Deadline) ->
    ok = code:atomic_load([{upgrade_target,path(New),upgrade_versions:code(New)}]),
    New = upgrade_target:value(),
    true = erlang:check_old_code(upgrade_target),
    check_workers(Workers,Old,Old-1,Deadline),
    retain_literal(Table,New),
    erlang:display({upgrade_phase,coexist,Old,New}),
    case New of
        2 ->
            %% Atomic loading never hard-purges the still executing old version.
            {error,[{upgrade_target,not_purged}]} = code:atomic_load(
                [{upgrade_target,path(3),upgrade_versions:code(3)}]),
            2 = upgrade_target:value(),
            check_workers(Workers,Old,Old-1,Deadline),
            erlang:display({upgrade_phase,third_rejected,2});
        3 -> ok
    end,
    false = code:soft_purge(upgrade_target),
    check_workers(Workers,Old,Old-1,Deadline),
    erlang:display({upgrade_phase,purge_refused,Old}),
    lists:foreach(fun({N,{Pid,_}}) ->
        true = erlang:check_process_code(Pid,upgrade_target),
        Ref = make_ref(),Pid ! {switch,self(),Ref},
        ExpectedState = 100*N+Old,
        receive {upgrade_switched,Ref,Pid,New,ExpectedState} -> ok
        after remaining(Deadline) -> error(upgrade_switch_timeout) end,
        false = erlang:check_process_code(Pid,upgrade_target)
    end,Workers),
    check_workers(Workers,New,New-1,Deadline),
    erlang:display({upgrade_phase,migrated,New}),
    true = code:soft_purge(upgrade_target),
    false = erlang:check_old_code(upgrade_target),
    New = upgrade_target:value(),
    check_literals(Table),
    erlang:display({upgrade_phase,purged,Old}).

check_workers(Workers,Version,Offset,Deadline) ->
    lists:foreach(fun({N,{Pid,_}}) ->
        true = is_process_alive(Pid),
        Ref = make_ref(),Pid ! {request,self(),Ref},
        Expected = 100*N+Offset,
        receive {upgrade_reply,Ref,Pid,Version,Expected,Literal} ->
            check_literal(Version,Literal)
        after remaining(Deadline) -> error(upgrade_request_timeout) end
    end,Workers).

retain_literal(Table,Version) ->
    Value = upgrade_target:literal(),check_literal(Version,Value),
    true = ets:insert(Table,{Version,Value}),
    put({upgrade_literal,Version},Value),ok.

check_literals(Table) ->
    true = erlang:garbage_collect(),
    lists:foreach(fun({Version,Value}) ->
        check_literal(Version,Value),
        Value = get({upgrade_literal,Version})
    end,ets:tab2list(Table)).

check_literal(Version,{generation,Version,Binary}) ->
    Expected = <<Version,(binary:copy(<<"0123456789abcdef">>,16))/binary>>,
    Expected = Binary,ok.
path(Version) -> "/signed-upgrade-fixture/"++integer_to_list(Version)++"/upgrade_target.beam".
remaining(Deadline) -> max(0,Deadline-erlang:monotonic_time(millisecond)).

-ifdef(KNYTOS_ERTS_NATIVE).
mark_normal(Lane,N,2) when N =< 2 -> Lane = erlang:system_info(knytos_scheduler_marker);
mark_normal(_,_,_) -> ok.
-else.
mark_normal(_,_,_) -> ok.
-endif.

handle_call(get,_,State) -> {reply,State,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.
reference() ->
    try
        {ok,Pid} = gen_server:start(?MODULE,[],[]),
        ok = gen_server:stop(Pid),
        erlang:display({upgrade_host_reference,pass}),halt(0)
    catch Class:Reason:Stack ->
        erlang:display({upgrade_host_reference,Class,Reason,Stack}),halt(2)
    end.
