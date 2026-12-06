%% SPDX-License-Identifier: Apache-2.0
-module(clock_refresh_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2,reference/0]).

start(normal,[]) -> gen_server:start_link(?MODULE,[],[]).
stop(_) -> ok.
init([]) ->
    Started = erlang:monotonic_time(millisecond),
    Deadline = Started+20000,
    Schedulers = erlang:system_info(schedulers_online),
    true = Schedulers =:= 1 orelse Schedulers =:= 2,
    Initial = erlang:system_time(nanosecond),
    true = Initial > 0,
    dictionary_cycle(),
    erlang:display({clock_refresh_phase,dictionary_checked,300}),
    %% All managed work sleeps longer than the original 5-second sample limit.
    %% The poller itself must arrange the refresh wake; producer traffic cannot.
    receive after 6500 -> ok end,
    AfterIdle = erlang:system_time(nanosecond),
    true = AfterIdle > 0,
    erlang:display({clock_refresh_phase,idle_complete}),
    Parent = self(),
    Workers = [{N,spawn_opt(fun() ->
        Lane = 1+(N rem Schedulers),
        Lane = erlang:system_info(scheduler_id),
        mark_normal(Lane,N,Schedulers),
        Count = reads(100,0),
        Parent ! {clock_worker_done,self(),N,Count}
    end,[monitor,{scheduler,1+(N rem Schedulers)}])} || N <- lists:seq(1,4)],
    lists:foreach(fun({N,{Pid,Ref}}) ->
        receive {clock_worker_done,Pid,N,3000} -> ok
        after remaining(Deadline) -> error(clock_worker_timeout) end,
        receive {'DOWN',Ref,process,Pid,normal} -> ok
        after remaining(Deadline) -> error(clock_worker_exit_timeout) end,
        erlang:display({clock_refresh_cleanup,N,Pid})
    end,Workers),
    Final = erlang:system_time(nanosecond),
    true = Final > 0,
    Elapsed = erlang:monotonic_time(millisecond)-Started,
    true = Elapsed >= 12500 andalso Elapsed < 20000,
    io:format("clock_refresh_service ready workers=4 reads=12000 idle_ms=6500 schedulers=~B~n",
              [Schedulers]),
    {ok,#{initial=>Initial,after_idle=>AfterIdle,final=>Final}}.

dictionary_cycle() ->
    Original = lists:sort(get()),
    Added = [{{clock_refresh_dictionary,N},{N,binary:copy(<<(N rem 256)>>,128),
              lists:seq(N,N+8)}} || N <- lists:seq(1,300)],
    lists:foreach(fun({K,V}) -> undefined = put(K,V) end,Added),
    true = erlang:garbage_collect(),
    lists:foreach(fun({K,V}) -> V = get(K) end,Added),
    All = lists:sort(Original++Added),
    All = lists:sort(get()),
    All = lists:sort(erase()),
    [] = get(),
    lists:foreach(fun({K,V}) -> undefined = put(K,V) end,Original),
    Original = lists:sort(get()),ok.

reads(0,Count) -> Count;
reads(N,Count) ->
    lists:foreach(fun(_) -> true = erlang:system_time(nanosecond) > 0 end,
                  lists:seq(1,30)),
    %% Batch the same read count across >6 seconds of concurrent traffic;
    %% the original 20-second budget also includes the 6.5-second idle phase.
    receive after 60 -> ok end,
    case N rem 10 of 0 -> true = erlang:garbage_collect(); _ -> ok end,
    reads(N-1,Count+30).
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
        {ok,Pid} = gen_server:start(?MODULE,[],[]),ok = gen_server:stop(Pid),
        erlang:display({clock_refresh_host_reference,pass}),halt(0)
    catch Class:Reason:Stack ->
        erlang:display({clock_refresh_host_reference,Class,Reason,Stack}),halt(2)
    end.
