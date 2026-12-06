%% SPDX-License-Identifier: Apache-2.0
-module(knytos_service_boot).
-export([run/0, start_application/1]).

run() ->
    try boot()
    catch Class:Reason:Stack ->
        erlang:display({knytos_beam_service_failed,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

boot() ->
    process_flag(trap_exit,true),
    Parent = self(),
    Timeout = knytos_service_image:boot_timeout(),
    Deadline = erlang:monotonic_time(millisecond) + Timeout,
    {Watch,WatchRef} = spawn_monitor(fun() ->
        Remaining = max(0,Deadline-erlang:monotonic_time(millisecond)),
        receive stop -> ok after Remaining ->
            erlang:display({knytos_beam_service_failed,boot_timeout}),
            erlang:halt(abort)
        end
    end),
    App = knytos_service_image:application(),
    Applications = knytos_service_image:applications(),
    BootFile = knytos_service_image:boot_file(),
    Init = spawn_link(fun() ->
        group_leader(self(),self()),
        init:boot_image([<<"-mode">>,<<"minimal">>,<<"-nostick">>,
            <<"-root">>,<<"/capsule">>,<<"-bindir">>,<<"/capsule/bin">>,
            <<"-boot">>,list_to_binary(BootFile),
            <<"-cache_boot_paths">>,<<"false">>],knytos_service_image:files(),Parent)
    end),
    receive {init_registered,Init} -> ok end,
    InitRef = monitor(process,Init),
    case init:notify_when_started(self()) of
        ok -> ok = init:wait_until_started();
        started -> ok
    end,
    {started,started} = init:get_status(),
    {"Knytos native application","1"} = init:script_id(),
    ExpectedBoot = BootFile ++ ".boot",
    ExpectedBoot = init:script_name(),
    erlang:display({knytos_beam_boot_file,ExpectedBoot,init:script_id()}),
    Running = application:which_applications(),
    Masters = lists:append([begin
        true = lists:keymember(A,1,Running),
        case Kind of
            library ->
                undefined = application_controller:get_master(A),
                {ok,[]} = application:get_key(A,mod),
                [];
            {callback,Callback} ->
                Master = application_controller:get_master(A), true = is_pid(Master),
                Ref = monitor(process,Master),
                true = is_process_alive(Master),
                Path = Directory ++ "/" ++ atom_to_list(Callback) ++ ".beam",
                Path = code:which(Callback),
                [{Ref,A,Master}]
        end
    end || {A,Kind,Directory} <- Applications]),
    true = is_process_alive(whereis(kernel_sup)),
    true = is_process_alive(Init),
    case erlang:monotonic_time(millisecond) =< Deadline of
        true -> ok;
        false -> error(boot_timeout)
    end,
    Watch ! stop,
    receive {'DOWN',WatchRef,process,Watch,normal} -> ok
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(boot_timeout)
    end,
    case erlang:monotonic_time(millisecond) =< Deadline of
        true -> ok;
        false -> error(boot_timeout)
    end,
    erlang:display({knytos_beam_service,App,started}),
    %% Retain the complete running VM graph. Only exact critical-process
    %% termination wakes this root; no timer polling or synthetic shutdown ack.
    receive
        {'DOWN',InitRef,process,Init,Reason} -> error({init_terminated,Reason});
        {'DOWN',Ref,process,Master,Reason} ->
            {Ref,FailedApp,Master} = lists:keyfind(Ref,1,Masters),
            error({application_terminated,FailedApp,Reason})
    end.

start_application(App) ->
    case application:load(App) of
        ok -> ok;
        LoadError -> application_failed(load,App,LoadError)
    end,
    case application:start_boot(App,temporary) of
        ok -> ok;
        StartError -> application_failed(start,App,StartError)
    end.

application_failed(Phase,App,Reason) ->
    erlang:display({knytos_beam_service_failed,application,Phase,App,Reason}),
    erlang:halt(abort).
