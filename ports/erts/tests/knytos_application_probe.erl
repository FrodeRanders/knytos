%% SPDX-License-Identifier: Apache-2.0
-module(knytos_application_probe).
-export([run/0, log/2]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_application_failure, Class, Reason, Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit, true),
    Tid = logger_config:new(logger),
    true = logger_config:create(Tid, primary,
        #{level => notice, metadata => #{}, filters => [],
          filter_default => log, handlers => [application_probe]}),
    true = logger_config:create(Tid, application_probe,
        #{id => application_probe, module => ?MODULE, level => all, filters => [],
          filter_default => log, config => #{recipient => self()}}),
    %% This metadata-only bootstrap application is loaded, never started.
    %% It makes no claim that kernel/stdlib services are running.
    Bootstrap = {application, knytos_runtime,
        [{description, "Native capsule metadata"}, {vsn, "1"},
         {modules, []}, {applications, []}]},
    Config = [{knytos_application_demo, [{initial, 41}, {observer, self()}]}],
    {ok, Controller} = application_controller:start_embedded(Bootstrap, Config),
    Controller = whereis(application_controller),
    erlang:display({beam_application_phase, controller_started}),
    Spec = {application, knytos_application_demo,
        [{description, "Knytos native OTP application"}, {vsn, "1.0"},
         {modules, [knytos_application_demo, knytos_application_counter]},
         {registered, [knytos_application_sup, knytos_application_counter]},
         {applications, []}, {mod, {knytos_application_demo, []}},
         {env, [{initial, 10}]}]},
    ok = application:load(Spec),
    {error, {already_loaded, knytos_application_demo}} = application:load(knytos_application_demo),
    {ok, 41} = application:get_env(knytos_application_demo, initial),
    cycle(41),
    ok = application:set_env(knytos_application_demo, initial, 73),
    cycle(73),
    ok = application:unload(knytos_application_demo),
    undefined = application:get_env(knytos_application_demo, initial),
    false = lists:keymember(knytos_application_demo, 1, application:loaded_applications()),
    [] = application:which_applications(),
    true = is_process_alive(Controller),
    erlang:display({knytos_beam_application, 2, 100, callbacks_pass}),
    erlang:halt(abort).

cycle(Initial) ->
    ok = application:start(knytos_application_demo),
    {error, {already_started, knytos_application_demo}} = application:start(knytos_application_demo),
    receive {application_callback, start, Initial, Sup} ->
        Sup = whereis(knytos_application_sup)
    after 2000 -> error(application_start_callback_timeout)
    end,
    {Server, Timer} = receive {application_counter_ready, Pid, Initial, T} -> {Pid, T}
                      after 2000 -> error(application_counter_timeout) end,
    {ok, knytos_application_demo} = application:get_application(Server),
    Master = application_controller:get_master(knytos_application_demo),
    true = is_pid(Master),
    Expected = Initial + 5050,
    Expected = calls(Server, 100),
    true = lists:keymember(knytos_application_demo, 1, application:which_applications()),
    WorkerRef = monitor(process, Server),
    SupRef = monitor(process, whereis(knytos_application_sup)),
    MasterRef = monitor(process, Master),
    ok = application:stop(knytos_application_demo),
    receive {application_callback, prep_stop, Initial} -> ok
    after 2000 -> error(application_prep_stop_timeout) end,
    receive {application_counter_terminated, Server, Expected} -> ok
    after 2000 -> error(application_worker_terminate_timeout) end,
    receive {application_callback, stop, Initial} -> ok
    after 2000 -> error(application_stop_callback_timeout) end,
    down(WorkerRef, shutdown),
    down(SupRef, shutdown),
    down(MasterRef, normal),
    false = erlang:read_timer(Timer),
    undefined = application_controller:get_master(knytos_application_demo),
    {error, {not_started, knytos_application_demo}} = application:stop(knytos_application_demo),
    receive
        {application_log,
         #{level := notice, msg := {report, #{label := {application_controller, exit},
           report := [{application, knytos_application_demo}, {exited, stopped}, {type, temporary}]}},
           meta := #{domain := [otp]}}} -> ok
    after 2000 -> error(application_log_timeout) end,
    erlang:display({beam_application_phase, cycle_pass, Initial, Expected}).

calls(Server, 0) -> gen_server:call(Server, get, 2000);
calls(Server, N) ->
    _ = gen_server:call(Server, {add, N}, 2000),
    calls(Server, N - 1).

down(Ref, Reason) ->
    receive {'DOWN', Ref, process, _Pid, Reason} -> ok
    after 2000 -> error({application_down_timeout, Reason}) end.

log(Event, #{config := #{recipient := Recipient}}) ->
    Recipient ! {application_log, Event},
    ok.
