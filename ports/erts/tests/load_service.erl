%% SPDX-License-Identifier: Apache-2.0
%% Nonempty on_load publication and rejected-load rollback through real OTP.
-module(load_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2,
         callback/2,reference/0]).

start(normal,[]) -> gen_server:start_link({local,?MODULE},?MODULE,[],[]).
stop(_) -> ok.

init([]) ->
    Deadline = erlang:monotonic_time(millisecond)+5000,
    %% The callback must not execute while the host captures/validates modules.
    undefined = ets:info(load_service_callbacks),
    Table = ets:new(load_service_callbacks,[named_table,public,set]),
    true = ets:insert(Table,{deadline,Deadline}),
    Systems = system_processes(),
    lists:foreach(fun({Role,Pid}) ->
        erlang:display({on_load_system,Role,Pid})
    end,Systems),
    attempt(load_ready,ok,success,Deadline),
    {initialized,42} = load_ready:value(),
    {module,load_ready} = code:ensure_loaded(load_ready),
    attempt(load_reject,rejected,reject1,Deadline),
    %% Retry only after the first load has returned its terminal failure and
    %% the exact callback monitor has completed. No uncertain request replays.
    attempt(load_reject,rejected,reject2,Deadline),
    [{callbacks,3}] = ets:lookup(Table,callbacks),
    true = erlang:monotonic_time(millisecond) =< Deadline,
    io:format("load_service ready success=1 rejected=2 callbacks=3 systems=6~n",[]),
    {ok,#{table=>Table,systems=>Systems}}.

callback(Module,Result) ->
    [{deadline,Deadline}] = ets:lookup(load_service_callbacks,deadline),
    Scratch = ets:new(on_load_scratch,[private]),
    true = ets:insert(Scratch,{bytes,binary:copy(<<7>>,16384)}),
    _ = ets:update_counter(load_service_callbacks,callbacks,{2,1},{callbacks,0}),
    Parent = whereis(?MODULE),
    Parent ! {on_load_entered,Module,self(),Scratch},
    receive {release_on_load,Parent} -> Result
    after remaining(Deadline) -> error(on_load_callback_timeout)
    end.

attempt(Module,Result,Role,Deadline) ->
    false = erlang:module_loaded(Module),
    false = erlang:function_exported(Module,value,0),
    Parent = self(),
    {Loader,LoaderRef} = spawn_monitor(fun() ->
        Reply = code:load_file(Module),
        Parent ! {load_result,self(),Reply}
    end),
    {Callback,Scratch} = receive {on_load_entered,Module,Pid,Table} -> {Pid,Table}
    after remaining(Deadline) -> error(on_load_entry_timeout) end,
    CallbackRef = monitor(process,Callback),
    %% An entered, blocked callback has not published executable exports yet.
    false = erlang:module_loaded(Module),
    false = erlang:function_exported(Module,value,0),
    Callback = ets:info(Scratch,owner),
    Callback ! {release_on_load,self()},
    receive {'DOWN',CallbackRef,process,Callback,Result} -> ok
    after remaining(Deadline) -> error(on_load_exit_timeout) end,
    Expected = case Result of ok -> {module,Module}; rejected -> {error,on_load_failure} end,
    receive {load_result,Loader,Expected} -> ok
    after remaining(Deadline) -> error(on_load_result_timeout) end,
    receive {'DOWN',LoaderRef,process,Loader,normal} -> ok
    after remaining(Deadline) -> error(loader_exit_timeout) end,
    undefined = ets:info(Scratch),
    case Result of
        ok -> true = erlang:module_loaded(Module),
              true = erlang:function_exported(Module,value,0);
        rejected -> false = erlang:module_loaded(Module),
                    false = erlang:function_exported(Module,value,0),
                    false = code:is_loaded(Module)
    end,
    erlang:display({on_load_cleanup,Role,Callback,Loader}).

system_processes() ->
    Specs = [{purger,erts_code_purger,high},{literals,erts_literal_area_collector,high},
             {signals_normal,erts_dirty_process_signal_handler,normal},
             {signals_high,erts_dirty_process_signal_handler,high},
             {signals_max,erts_dirty_process_signal_handler,max},
             {traces,erts_trace_cleaner,normal}],
    Processes = [{Pid,process_info(Pid,[initial_call,priority,message_queue_data])}
                 || Pid <- processes()],
    [{Role,begin
        [Pid] = [P || {P,[{initial_call,{M,start,0}},{priority,Prio},
                          {message_queue_data,off_heap}]} <- Processes,
                         M =:= Module,Prio =:= Priority],
        true = is_process_alive(Pid),Pid
    end} || {Role,Module,Priority} <- Specs].

remaining(Deadline) -> max(0,Deadline-erlang:monotonic_time(millisecond)).
handle_call(get,_,State) -> {reply,State,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.

reference() ->
    try
        {ok,Pid} = gen_server:start({local,?MODULE},?MODULE,[],[]),
        ok = gen_server:stop(Pid),
        undefined = ets:info(load_service_callbacks),
        erlang:display({on_load_host_reference,pass}),halt(0)
    catch Class:Reason:Stack ->
        erlang:display({on_load_host_reference,Class,Reason,Stack}),halt(2)
    end.
