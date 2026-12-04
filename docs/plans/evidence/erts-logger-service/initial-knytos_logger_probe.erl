%% SPDX-License-Identifier: Apache-2.0
-module(knytos_logger_probe).
-export([run/0, produce/2, sink/2, route/2, log/2,
         adding_handler/1, changing_config/3, removing_handler/1]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_logger_failure, Class, Reason, Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit, true),
    true = register(knytos_logger_observer, self()),
    {ok, Logger} = logger_server:start_link(),
    Logger = whereis(logger),
    Logger = ets:info(logger, owner),
    Simple = whereis(logger_simple_h),
    true = is_pid(Simple),
    SimpleRef = monitor(process, Simple),
    ok = logger:remove_handler(simple),
    down(SimpleRef),
    undefined = whereis(logger_simple_h),
    ok = logger:set_primary_config(level, info),
    info = maps:get(level, logger:get_primary_config()),
    Parent = self(),
    Sinks = maps:from_list([{Id, spawn_monitor(?MODULE, sink, [Parent, Id])}
                           || Id <- [alpha, beta, combined]]),
    maps:foreach(fun(Id, {Pid, _}) ->
        Filter = case Id of combined -> all; _ -> Id end,
        ok = logger:add_handler(Id, ?MODULE,
            #{filters => [{log_id, {fun ?MODULE:route/2, Filter}}],
              config => #{recipient => Pid}}),
        {ok, #{config := #{recipient := Pid}}} = logger:get_handler_config(Id)
    end, Sinks),
    erlang:display({beam_logger_phase, service_started}),
    #{alpha := 20, beta := 20, combined := 40} = phase(20, true, Sinks),
    {error, {invalid_level, bogus}} = logger:set_handler_config(alpha, level, bogus),
    {ok, #{level := all}} = logger:get_handler_config(alpha),
    ok = logger:set_handler_config(alpha, level, error),
    {ok, #{level := error}} = logger:get_handler_config(alpha),
    #{alpha := 0, beta := 10, combined := 20} = phase(10, false, Sinks),
    erlang:display({beam_logger_phase, routing_pass}),
    maps:foreach(fun(Id, _) ->
        ok = logger:remove_handler(Id),
        receive {handler_removed, Id} -> ok
        after 2000 -> error({handler_remove_timeout, Id}) end
    end, Sinks),
    [] = logger:get_handler_ids(),
    maps:foreach(fun(_Id, {Pid, Ref}) -> Pid ! stop, down(Ref) end, Sinks),
    LoggerRef = monitor(process, Logger),
    ok = gen_server:stop(Logger, normal, 2000),
    down(LoggerRef),
    undefined = whereis(logger),
    undefined = ets:info(logger),
    erlang:display({beam_logger_phase, service_stopped}),
    erlang:display({knytos_beam_logger, 60, 20, 30, routing_pass}),
    erlang:halt(abort).

phase(Count, AlphaEnabled, Sinks) ->
    Producers = maps:from_list([{Id, spawn_monitor(?MODULE, produce, [Id, Count])}
                               || Id <- [alpha, beta]]),
    maps:foreach(fun(_, {Pid, _}) -> Pid ! emit end, Producers),
    Expected = Count * case AlphaEnabled of true -> 4; false -> 3 end,
    Counts = collect(Expected, Count, AlphaEnabled, Sinks, Producers, #{},
                     #{alpha => 0, beta => 0, combined => 0}),
    maps:foreach(fun(_, {_Pid, Ref}) -> down(Ref) end, Producers),
    receive {routed, _, _, _} -> error(unexpected_routed_log)
    after 0 -> ok end,
    Counts.

produce(Id, Count) ->
    ok = logger:set_process_metadata(#{log_id => Id, stream_owner => self()}),
    receive emit -> ok after 2000 -> error(logger_producer_start_timeout) end,
    emit(Count).

emit(0) -> ok;
emit(N) ->
    ok = logger:info(#{sequence => N}, #{domain => [knytos, logger_probe]}),
    emit(N - 1).

collect(0, _, _, _, _, _, Counts) -> Counts;
collect(Left, Count, AlphaEnabled, Sinks, Producers, Seen, Counts) ->
    receive
        {routed, SinkPid, Sink, #{level := info, msg := {report, #{sequence := N}},
                                 meta := #{pid := Pid, stream_owner := Pid,
                                           log_id := Id, domain := [knytos, logger_probe]}}} ->
            {SinkPid, _} = maps:get(Sink, Sinks),
            {Pid, _} = maps:get(Id, Producers),
            true = N > 0 andalso N =< Count,
            true = Sink =:= combined orelse Sink =:= Id,
            true = Sink =/= alpha orelse AlphaEnabled,
            Key = {Sink, Id, N},
            false = maps:is_key(Key, Seen),
            collect(Left - 1, Count, AlphaEnabled, Sinks, Producers,
                    Seen#{Key => true}, Counts#{Sink := maps:get(Sink, Counts) + 1});
        {'DOWN', _, process, Pid, Reason} when Reason =/= normal ->
            error({logger_producer_failed, Pid, Reason})
    after 2000 -> error({logger_routing_timeout, Left, Counts})
    end.

sink(Parent, Id) ->
    receive
        {sink_log, Id, #{level := Level, msg := {report, Report},
                        meta := #{pid := Pid, log_id := LogId}} = Event} ->
            case Id of
                combined -> erlang:display({beam_logger_event, Level, Pid, LogId, Report});
                _ -> ok
            end,
            Parent ! {routed, self(), Id, Event},
            sink(Parent, Id);
        stop -> ok
    end.

route(#{meta := #{log_id := Id}} = Event, Filter)
  when Filter =:= all; Filter =:= Id -> Event;
route(_Event, _Filter) -> stop.

log(Event, #{id := Id, config := #{recipient := Recipient}}) ->
    Recipient ! {sink_log, Id, Event},
    ok.

adding_handler(Config) -> {ok, Config}.
changing_config(_SetOrUpdate, _Old, New) -> {ok, New}.
removing_handler(#{id := Id}) ->
    %% Callback runs in a real logger configuration worker. Its caller is
    %% recorded explicitly in the configuration, independent of producers.
    whereis(knytos_logger_observer) ! {handler_removed, Id},
    ok.

down(Ref) ->
    receive {'DOWN', Ref, process, _Pid, normal} -> ok
    after 2000 -> error(logger_down_timeout) end.
