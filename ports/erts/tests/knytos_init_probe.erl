%% SPDX-License-Identifier: Apache-2.0
-module(knytos_init_probe).
-export([run/0, boot_application/1, log/2]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_init_failure, Class, Reason, Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit, true),
    Tid = logger_config:new(logger),
    true = logger_config:create(Tid, primary,
        #{level => notice, metadata => #{}, filters => [],
          filter_default => log, handlers => [init_probe]}),
    true = logger_config:create(Tid, init_probe,
        #{id => init_probe, module => ?MODULE, level => all, filters => [],
          filter_default => log, config => #{recipient => self()}}),
    %% Loaded metadata only; the full kernel application is not started.
    Bootstrap = {application, knytos_runtime,
        [{description, "Native capsule metadata"}, {vsn, "1"},
         {modules, []}, {applications, []}]},
    Observer = self(),
    Id = {"Knytos native init", "1"},
    Script = {script, Id,
        [{preLoaded, [init, application, application_controller, application_master]},
         {kernelProcess, application_controller, {application_controller, start, [Bootstrap]}},
         {apply, {init, run_on_load_handlers, []}},
         {apply, {?MODULE, boot_application, [Observer]}},
         {progress, started}]},
    BootArgs = [<<"-mode">>, <<"embedded">>, <<"-knytos_probe">>, <<"init-script">>,
                <<"--">>, <<"plain-probe">>],
    Init = spawn_link(fun() ->
        group_leader(self(), self()),
        init:boot_embedded(BootArgs, Script, Observer)
    end),
    receive {init_registered, Init} -> ok
    after 2000 -> error(init_registration_timeout) end,
    Init = whereis(init),
    ok = init:notify_when_started(self()),
    Boot = receive {boot_script_application_started, Pid} -> Pid
           after 2000 -> error(init_script_timeout) end,
    BootRef = monitor(process, Boot),
    {starting, starting} = init:get_status(),
    Id = init:script_id(),
    {ok, [["init-script"]]} = init:get_argument(knytos_probe),
    ["plain-probe"] = init:get_plain_arguments(),
    Controller = whereis(application_controller),
    true = is_pid(Controller),
    {links, Links} = process_info(Init, links),
    true = lists:member(Controller, Links),
    receive {application_callback, start, 41, Sup} ->
        Sup = whereis(knytos_application_sup)
    after 2000 -> error(init_application_callback_timeout) end,
    {Server, Timer} = receive {application_counter_ready, Pid1, 41, T} -> {Pid1, T}
                      after 2000 -> error(init_counter_timeout) end,
    Boot ! {release_boot_script, Observer},
    ok = init:wait_until_started(),
    down(BootRef, normal),
    {started, started} = init:get_status(),
    started = init:notify_when_started(self()),
    erlang:display({beam_init_phase, script_started}),
    {ok, knytos_application_demo} = application:get_application(Server),
    5091 = calls(Server, 100),
    Master = application_controller:get_master(knytos_application_demo),
    WorkerRef = monitor(process, Server),
    SupRef = monitor(process, whereis(knytos_application_sup)),
    MasterRef = monitor(process, Master),
    ok = application:stop(knytos_application_demo),
    receive {application_callback, prep_stop, 41} -> ok
    after 2000 -> error(init_application_prep_stop_timeout) end,
    receive {application_counter_terminated, Server, 5091} -> ok
    after 2000 -> error(init_worker_terminate_timeout) end,
    receive {application_callback, stop, 41} -> ok
    after 2000 -> error(init_application_stop_timeout) end,
    down(WorkerRef, shutdown),
    down(SupRef, shutdown),
    down(MasterRef, normal),
    false = erlang:read_timer(Timer),
    receive
        {init_log, #{level := notice,
          msg := {report, #{label := {application_controller, exit},
            report := [{application, knytos_application_demo}, {exited, stopped}, {type, temporary}]}},
          meta := #{domain := [otp]}}} -> ok
    after 2000 -> error(init_application_log_timeout) end,
    ok = application:unload(knytos_application_demo),
    true = is_process_alive(Init),
    true = is_process_alive(Controller),
    {started, started} = init:get_status(),
    erlang:display({beam_init_phase, application_stop_pass}),
    erlang:display({knytos_beam_init, init_script, 5091, boot_pass}),
    erlang:halt(abort).

%% Executed by the actual init boot worker through eval_script's apply command.
boot_application(Observer) ->
    Spec = {application, knytos_application_demo,
        [{description, "Knytos native OTP application"}, {vsn, "1.0"},
         {modules, [knytos_application_demo, knytos_application_counter]},
         {registered, [knytos_application_sup, knytos_application_counter]},
         {applications, []}, {mod, {knytos_application_demo, []}},
         {env, [{initial, 10}]}]},
    ok = application:load(Spec),
    ok = application:set_env(knytos_application_demo, initial, 41),
    ok = application:set_env(knytos_application_demo, observer, Observer),
    ok = application:start(knytos_application_demo),
    Observer ! {boot_script_application_started, self()},
    receive {release_boot_script, Observer} -> ok
    after 2000 -> error(init_boot_release_timeout) end.

calls(Server, 0) -> gen_server:call(Server, get, 2000);
calls(Server, N) ->
    _ = gen_server:call(Server, {add, N}, 2000),
    calls(Server, N - 1).

down(Ref, Reason) ->
    receive {'DOWN', Ref, process, _Pid, Reason} -> ok
    after 2000 -> error({init_down_timeout, Reason}) end.

log(Event, #{config := #{recipient := Recipient}}) ->
    Recipient ! {init_log, Event},
    ok.
