%% SPDX-License-Identifier: Apache-2.0
-module(timer_latency_service).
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
    true = erlang:system_time(nanosecond) > 0,
    erlang:display({timer_probe_started,Started,20000}),
    receive after 6500 -> ok end,
    true = erlang:system_time(nanosecond) > 0,
    erlang:display({timer_probe_idle_complete,
                    erlang:monotonic_time(millisecond)-Started}),
    Parent = self(), Token = make_ref(),
    Workers = [begin
        Lane = 1+(N rem Schedulers),
        {Pid,Ref} = spawn_opt(fun() ->
            Lane = erlang:system_info(scheduler_id),
            mark_normal(Lane,N,Schedulers),
            Origin = erlang:monotonic_time(microsecond),
            Stats = reads(Parent,Token,N,Origin,0,0,0,0,{0,0,0,0,0,0}),
            Parent ! {timer_probe_done,Token,N,self(),Stats}
        end,[monitor,{scheduler,Lane}]),
        erlang:display({timer_probe_worker,N,Pid,Lane}),
        {N,Pid,Ref,false,false,none}
    end || N <- lists:seq(1,4)],
    collect(Token,Workers,Started,Deadline),
    Elapsed = erlang:monotonic_time(millisecond)-Started,
    case Elapsed < 20000 of
        true -> ok;
        false -> erlang:display({timer_probe_deadline,Elapsed}),error(timer_probe_timeout)
    end,
    erlang:display({timer_probe_complete,Elapsed}),
    io:format("timer_latency_service ready workers=4 reads=12000 wait_ms=2 schedulers=~B~n",
              [Schedulers]),
    {ok,Elapsed}.

%% Deliberate timer workload. Neither these sleeps nor progress messages are
%% readiness polling. The original fixture's one operation deadline is retained.
reads(_,_,_,Origin,3000,Sum,Min,Max,Bins) ->
    {3000,erlang:monotonic_time(microsecond)-Origin,Sum,Min,Max,Bins};
reads(Parent,Token,Id,Origin,Count,Sum,Min,Max,Bins) ->
    true = erlang:system_time(nanosecond) > 0,
    Before = erlang:monotonic_time(microsecond),
    receive after 2 -> ok end,
    Wait = erlang:monotonic_time(microsecond)-Before,
    true = Wait >= 0,
    Next = Count+1, Total = Sum+Wait,
    Low = case Count of 0 -> Wait; _ -> min(Min,Wait) end,
    High = max(Max,Wait), Histogram = bucket(Wait,Bins),
    case Next rem 100 of 0 -> true = erlang:garbage_collect(); _ -> ok end,
    case Next rem 250 of
        0 -> Parent ! {timer_probe_progress,Token,Id,self(),
              {Next,erlang:monotonic_time(microsecond)-Origin,Total,Low,High,Histogram}};
        _ -> ok
    end,
    reads(Parent,Token,Id,Origin,Next,Total,Low,High,Histogram).

bucket(Us,{A,B,C,D,E,F}) when Us < 2000 -> {A+1,B,C,D,E,F};
bucket(Us,{A,B,C,D,E,F}) when Us < 4000 -> {A,B+1,C,D,E,F};
bucket(Us,{A,B,C,D,E,F}) when Us < 8000 -> {A,B,C+1,D,E,F};
bucket(Us,{A,B,C,D,E,F}) when Us < 16000 -> {A,B,C,D+1,E,F};
bucket(Us,{A,B,C,D,E,F}) when Us < 32000 -> {A,B,C,D,E+1,F};
bucket(_,{A,B,C,D,E,F}) -> {A,B,C,D,E,F+1}.

collect(Token,Workers,Started,Deadline) ->
    case lists:all(fun({_,_,_,Done,Down,_}) -> Done andalso Down end,Workers) of
        true -> ok;
        false -> receive
            {timer_probe_progress,Token,Id,Pid,Stats} ->
                {Id,Pid,Ref,false,Down,Previous} = lists:keyfind(Pid,2,Workers),
                {Count,_,_,_,_,_} = Stats,
                Expected = case Previous of none -> 250; _ -> element(1,Previous)+250 end,
                Expected = Count,
                erlang:display({timer_probe_progress,Id,Pid,Stats}),
                collect(Token,lists:keyreplace(Pid,2,Workers,
                    {Id,Pid,Ref,false,Down,Stats}),Started,Deadline);
            {timer_probe_done,Token,Id,Pid,Stats} ->
                {3000,_,_,_,_,_} = Stats,
                {Id,Pid,Ref,false,Down,Previous} = lists:keyfind(Pid,2,Workers),
                {3000,_,_,_,_,_} = Previous,
                Next = finish({Id,Pid,Ref,true,Down,Stats}),
                collect(Token,lists:keyreplace(Pid,2,Workers,Next),Started,Deadline);
            {'DOWN',Ref,process,Pid,normal} ->
                {Id,Pid,Ref,Done,false,Stats} = lists:keyfind(Pid,2,Workers),
                Next = finish({Id,Pid,Ref,Done,true,Stats}),
                collect(Token,lists:keyreplace(Pid,2,Workers,Next),Started,Deadline);
            {'DOWN',Ref,process,Pid,Reason} ->
                {Id,Pid,Ref,_,_,_} = lists:keyfind(Pid,2,Workers),
                error({timer_probe_worker_exit,Id,Reason})
        after max(0,Deadline-erlang:monotonic_time(millisecond)) ->
            %% Keep all monitor/worker identities through the terminal error.
            %% Summaries are lower bounds at the last delivered checkpoint;
            %% no incomplete worker is declared cancelled or released.
            Elapsed = erlang:monotonic_time(millisecond)-Started,
            lists:foreach(fun({Id,Pid,_,Done,Down,Stats}) ->
                erlang:display({timer_probe_pending,Id,Pid,Done,Down,Stats})
            end,Workers),
            erlang:display({timer_probe_deadline,Elapsed}),error(timer_probe_timeout)
        end
    end.

finish({Id,Pid,Ref,true,true,Stats}) ->
    erlang:display({timer_probe_cleanup,Id,Pid}),{Id,Pid,Ref,true,true,Stats};
finish(Worker) -> Worker.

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
        erlang:display({timer_probe_host_reference,pass}),halt(0)
    catch Class:Reason:Stack ->
        erlang:display({timer_probe_host_reference,Class,Reason,Stack}),halt(2)
    end.
